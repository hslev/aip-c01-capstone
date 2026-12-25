import type { PDFPageProxy } from "pdfjs-dist";

import type { PageArea } from "./page-area";

export type Pdf = {
  readonly pageCount: number;
  // Fills `canvas` with one area of a page and outlines `marks` in it, unless
  // `signal` has been aborted by then. Rejects if the page can't be drawn.
  readonly draw: (
    canvas: HTMLCanvasElement,
    area: PageArea,
    options?: { readonly marks?: readonly PageArea[]; readonly signal?: AbortSignal },
  ) => Promise<void>;
};

// How many pixels a whole page's width gets: sharp on a dense screen, and small
// enough to draw at once.
const PAGE_PIXELS = 1600;
const MARK_COLOUR = "#d97706";
const MARK_PIXELS = 4;

async function render(page: PDFPageProxy, area: PageArea): Promise<HTMLCanvasElement> {
  const viewport = page.getViewport({ scale: PAGE_PIXELS / page.getViewport({ scale: 1 }).width });
  // Its own canvas, because pdf.js refuses to draw twice on one at the same time.
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(viewport.width * area.width);
  canvas.height = Math.round(viewport.height * area.height);
  const [x, y] = [viewport.width * area.left, viewport.height * area.top];
  await page.render({ canvas, viewport, transform: [1, 0, 0, 1, -x, -y] }).promise;
  return canvas;
}

function outline(canvas: HTMLCanvasElement, area: PageArea, marks: readonly PageArea[]): void {
  const context = canvas.getContext("2d");
  if (context === null) {
    return;
  }
  const [xScale, yScale] = [canvas.width / area.width, canvas.height / area.height];
  context.strokeStyle = MARK_COLOUR;
  context.lineWidth = MARK_PIXELS;
  for (const mark of marks) {
    if (mark.page === area.page) {
      context.strokeRect(
        (mark.left - area.left) * xScale - MARK_PIXELS,
        (mark.top - area.top) * yScale - MARK_PIXELS,
        mark.width * xScale + 2 * MARK_PIXELS,
        mark.height * yScale + 2 * MARK_PIXELS,
      );
    }
  }
}

// Loads pdf.js only when somebody looks at a document: it is larger than the app.
async function loadPdfjs() {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL(
    "pdfjs-dist/build/pdf.worker.min.mjs",
    import.meta.url,
  ).href;
  return pdfjs;
}

// Opens a PDF somebody uploaded, so nothing in it is trusted: pdf.js runs none of its
// scripts, and only pictures of its pages reach the screen. Rejects if it can't be read.
export async function openPdf(bytes: ArrayBuffer): Promise<Pdf> {
  const pdfjs = await loadPdfjs();
  // vite.config.ts puts pdf.js's own files there.
  const files = `${import.meta.env.BASE_URL}assets/pdfjs-${pdfjs.version}/`;
  const pdf = await pdfjs.getDocument({
    data: bytes,
    // For documents that name a font without bringing it.
    standardFontDataUrl: files,
    // The CSP allows no WebAssembly. The JavaScript versions of the same decoders
    // read the image formats scanners like to use.
    wasmUrl: files,
    useWasm: false,
  }).promise;
  return {
    pageCount: pdf.numPages,
    draw: async (canvas, area, { marks = [], signal } = {}) => {
      const drawn = await render(await pdf.getPage(area.page), area);
      if (signal?.aborted === true) {
        return;
      }
      outline(drawn, area, marks);
      canvas.width = drawn.width;
      canvas.height = drawn.height;
      canvas.getContext("2d")?.drawImage(drawn, 0, 0);
    },
  };
}
