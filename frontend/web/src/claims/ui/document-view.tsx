import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/shared/ui/button";

import type { ClaimDetail } from "../hooks/use-claim";
import {
  cropAround,
  fullPage,
  type PageArea,
  type Pdf,
  useClaimDocument,
} from "../hooks/use-claim-document";
import type { ReviewRow } from "../hooks/use-review";
import { FIELD_NAMES } from "./field-names";

const UNREADABLE_TEXT = "The document can't be shown.";

// One picture of the document. Give it a new key for another area: a canvas shows only
// what was drawn on it last, and drawing takes a moment.
function Picture({
  document,
  area,
  marks,
  label,
}: {
  document: Pdf;
  area: PageArea;
  marks: readonly PageArea[];
  label: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [hasFailed, setHasFailed] = useState(false);

  // The canvas is outside React, so an effect draws on it.
  useEffect(() => {
    const canvas = ref.current;
    const leaving = new AbortController();
    async function draw(target: HTMLCanvasElement): Promise<void> {
      try {
        await document.draw(target, area, { marks, signal: leaving.signal });
      } catch {
        if (!leaving.signal.aborted) {
          setHasFailed(true);
        }
      }
    }
    if (canvas !== null) {
      void draw(canvas);
    }
    return () => {
      leaving.abort();
    };
  }, [document, area, marks]);

  return hasFailed ? (
    <p className="text-sm">{UNREADABLE_TEXT}</p>
  ) : (
    <figure aria-label={label}>
      <canvas ref={ref} className="w-full rounded-md border bg-white" />
    </figure>
  );
}

const NO_MARKS: readonly PageArea[] = [];

function Pages({ document, firstPage }: { document: Pdf; firstPage: number }) {
  const [page, setPage] = useState(firstPage);
  const [area, setArea] = useState(() => fullPage(firstPage));
  const turnTo = (next: number) => {
    setPage(next);
    setArea(fullPage(next));
  };
  const label = `Page ${page} of ${document.pageCount}`;
  return (
    <>
      <div className="flex items-center gap-2 text-sm">
        <Button
          size="icon-xs"
          variant="outline"
          aria-label="Previous page"
          disabled={page <= 1}
          onClick={() => {
            turnTo(page - 1);
          }}
        >
          <ChevronLeft aria-hidden />
        </Button>
        <output className="tabular-nums">{label}</output>
        <Button
          size="icon-xs"
          variant="outline"
          aria-label="Next page"
          disabled={page >= document.pageCount}
          onClick={() => {
            turnTo(page + 1);
          }}
        >
          <ChevronRight aria-hidden />
        </Button>
      </div>
      <Picture key={page} document={document} area={area} marks={NO_MARKS} label={label} />
    </>
  );
}

function FieldInDocument({ document, row }: { document: Pdf; row: ReviewRow }) {
  const [wantsPages, setWantsPages] = useState(false);
  const [area] = useState(() => {
    const [first, ...others] = row.boxes;
    return first === undefined ? null : cropAround([first, ...others]);
  });
  if (area === null || wantsPages) {
    return <Pages document={document} firstPage={area?.page ?? 1} />;
  }
  return (
    <>
      <Picture
        document={document}
        area={area}
        marks={row.boxes}
        label={`${FIELD_NAMES[row.field]} on page ${area.page}`}
      />
      <Button
        size="sm"
        variant="outline"
        className="self-start"
        onClick={() => {
          setWantsPages(true);
        }}
      >
        Show the whole page
      </Button>
    </>
  );
}

// Where a field stands in the Claim's Proof of Loss: a crop if the place is known, and
// whole pages to look through if it isn't.
export function DocumentView({
  claim,
  row,
  onClose,
}: {
  claim: ClaimDetail;
  row: ReviewRow;
  onClose: () => void;
}) {
  const { document, hasFailed } = useClaimDocument(claim);
  return (
    <section
      aria-label="Document"
      // Above the table, and in view while it scrolls, until there is room beside it.
      className="sticky top-0 flex flex-col gap-2 rounded-lg border bg-background p-3 max-xl:order-first max-xl:max-h-[42svh] max-xl:overflow-y-auto xl:top-4 xl:self-start"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-medium">{FIELD_NAMES[row.field]}</h2>
        <Button size="icon-xs" variant="ghost" aria-label="Close the document" onClick={onClose}>
          <X aria-hidden />
        </Button>
      </div>
      {/* Always there, so a screen reader announces each change of its text. */}
      <output className="text-sm empty:hidden">
        {hasFailed && UNREADABLE_TEXT}
        {document === undefined && !hasFailed && "Loading the document…"}
      </output>
      {document !== undefined && <FieldInDocument key={row.field} document={document} row={row} />}
    </section>
  );
}
