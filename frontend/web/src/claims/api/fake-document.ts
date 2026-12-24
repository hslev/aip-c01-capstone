import type { PageArea, Pdf } from "@/shared/pdf";

import type { ClaimField, FieldKey, PageBox } from "./claims-api";

const FIRST_LINE = 0.06;
const LINE_HEIGHT = 0.04;
const VALUE_BOX = { page: 1, left: 0.45, width: 0.35, height: 0.02 } as const;
// US Letter, in pixels.
const PAGE = { width: 1224, height: 1584 } as const;
const BASELINE = 0.8;

// Where the made-up document says the field in this place of the form.
export function boxOnLine(line: number): PageBox {
  return { ...VALUE_BOX, top: FIRST_LINE + line * LINE_HEIGHT };
}

function drawPage(
  canvas: HTMLCanvasElement,
  area: PageArea,
  { lines, marks }: { lines: readonly (readonly [FieldKey, string])[]; marks: readonly PageArea[] },
): void {
  canvas.width = PAGE.width * area.width;
  canvas.height = PAGE.height * area.height;
  // null where there is no real browser, as in component tests.
  const context = canvas.getContext("2d");
  if (context === null) {
    return;
  }
  context.fillStyle = "white";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.translate(-PAGE.width * area.left, -PAGE.height * area.top);
  context.fillStyle = "black";
  context.font = "22px serif";
  for (const [index, [field, value]] of lines.entries()) {
    const box = boxOnLine(index);
    const baseline = PAGE.height * (box.top + box.height * BASELINE);
    context.fillText(field, PAGE.width * 0.08, baseline);
    context.fillText(value, PAGE.width * box.left, baseline);
  }
  context.strokeStyle = "#d97706";
  context.lineWidth = 3;
  for (const mark of marks) {
    context.strokeRect(
      PAGE.width * mark.left,
      PAGE.height * mark.top,
      PAGE.width * mark.width,
      PAGE.height * mark.height,
    );
  }
}

// A one-page document with one line per field, so that demo mode has something to
// crop. It is drawn, not a PDF: the journeys on the deployed build read a real one.
export function createFakeDocument(fields: readonly ClaimField[]): Pdf {
  const lines = fields.map(({ field, raw }) => [field, raw ?? ""] as const);
  return {
    pageCount: 1,
    // Async, so that a page that isn't there rejects.
    draw: async (canvas, area, { marks = [], signal } = {}) => {
      if (area.page !== 1) {
        throw new RangeError(`there is no page ${area.page}`);
      }
      if (signal?.aborted !== true) {
        drawPage(canvas, area, { lines, marks });
      }
      return Promise.resolve();
    },
  };
}
