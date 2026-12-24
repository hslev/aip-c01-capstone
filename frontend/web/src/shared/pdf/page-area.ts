// A part of one page, in fractions of it (0 to 1) from the top left.
export type PageArea = {
  // From 1, as a reader counts pages.
  readonly page: number;
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
};

// Around the box itself, so that its outline doesn't touch the picture's edge.
const MARGIN = 0.02;
// Half a line of the form and a few lines of it: enough to see the printed label.
const LEAST_WIDTH = 0.5;
const LEAST_HEIGHT = 0.1;

export function fullPage(page: number): PageArea {
  return { page, left: 0, top: 0, width: 1, height: 1 };
}

// Where a stretch from `start` to `end` lands when it is widened to `least` and kept
// on the page.
function widen(start: number, end: number, least: number): readonly [number, number] {
  const size = Math.min(1, Math.max(least, end - start + 2 * MARGIN));
  const from = (start + end) / 2 - size / 2;
  return [Math.min(Math.max(0, from), 1 - size), size];
}

// The part of the page to show for a value that stands in `boxes`, of which there is
// at least one. Boxes on a later page than the first one's are left out.
export function cropAround(boxes: readonly [PageArea, ...PageArea[]]): PageArea {
  const [{ page }] = boxes;
  const here = boxes.filter((box) => box.page === page);
  const [left, width] = widen(
    Math.min(...here.map((box) => box.left)),
    Math.max(...here.map((box) => box.left + box.width)),
    LEAST_WIDTH,
  );
  const [top, height] = widen(
    Math.min(...here.map((box) => box.top)),
    Math.max(...here.map((box) => box.top + box.height)),
    LEAST_HEIGHT,
  );
  return { page, left, top, width, height };
}
