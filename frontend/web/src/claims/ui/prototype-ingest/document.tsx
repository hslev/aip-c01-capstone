// PROTOTYPE (throwaway): a specimen Proof of Loss page drawn in HTML, with the
// extracted values at their BDA boxes. Stands in for the rendered PDF page.
import { cn } from "cn";

import { BOXES, FIELDS, type Box, type Extraction } from "./fixtures";

type Props = {
  readonly extraction: Record<string, Extraction> | null;
  readonly highlight?: string | null;
  readonly onPick?: (key: string) => void;
  readonly unreadable?: boolean;
  readonly className?: string;
};

const SECTIONS: readonly { label: string; y: number }[] = [
  { label: "Policyholder information", y: 0.105 },
  { label: "Cause of loss", y: 0.335 },
  { label: "Title and occupancy", y: 0.425 },
  { label: "Claim: Coverage A (building) / Coverage B (contents)", y: 0.515 },
  { label: "Sworn statement and signature", y: 0.74 },
];

export function ProofOfLossPage({
  extraction,
  highlight,
  onPick,
  unreadable = false,
  className,
}: Props) {
  return (
    <div
      className={cn(
        "relative aspect-[8.5/11] w-full overflow-hidden rounded-sm border bg-white font-serif text-[10px] text-neutral-800 shadow-md",
        unreadable && "blur-[1.5px] grayscale",
        className,
      )}
    >
      <div className="absolute inset-x-[6%] top-[3%] flex items-baseline justify-between border-b border-neutral-800 pb-1">
        <span className="text-[11px] font-bold">NFIP · PROOF OF LOSS</span>
        <span className="text-[8px]">FEMA FF-206-FY-21-108 (3/21)</span>
      </div>
      <div className="absolute top-[7.5%] left-[6%] text-[7px] tracking-widest text-red-600/70">
        SPECIMEN · SYNTHETIC · POLICYHOLDER-PREPARED
      </div>
      {SECTIONS.map((s) => (
        <div
          key={s.label}
          className="absolute inset-x-[6%] bg-neutral-800 px-1 text-[8px] font-bold text-white uppercase"
          style={{ top: `${s.y * 100}%` }}
        >
          {s.label}
        </div>
      ))}
      <div className="absolute top-[57.5%] left-[6%] text-[8px] leading-[2.6]">
        <div>Coverage A</div>
        <div>Coverage B</div>
        <div className="mt-[2px] font-bold">Net amount claimed</div>
      </div>
      <p className="absolute inset-x-[6%] top-[77%] text-[6.5px] leading-snug text-neutral-500">
        I swear that the information above is true… (four sworn-statement paragraphs, abbreviated
        for the specimen)
      </p>
      {FIELDS.map((def) => {
        const box = BOXES[def.key];
        if (!box) return null;
        const ex = extraction?.[def.key];
        return (
          <FieldBox
            key={def.key}
            box={box}
            label={def.label}
            text={
              unreadable ? "▒▒▒▒▒▒" : ex ? (def.kind === "bool" ? "M. T. Alvarez" : ex.raw) : ""
            }
            active={highlight === def.key}
            {...(onPick ? { onClick: () => onPick(def.key) } : {})}
            signature={def.kind === "bool"}
          />
        );
      })}
    </div>
  );
}

function FieldBox({
  box,
  label,
  text,
  active,
  onClick,
  signature,
}: {
  box: Box;
  label: string;
  text: string;
  active: boolean;
  onClick?: () => void;
  signature: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={`Source of ${label}`}
      className={cn(
        "absolute flex flex-col items-start justify-end border-b border-neutral-400 px-0.5 text-left transition",
        onClick && "cursor-pointer hover:bg-sky-100/60",
        active && "z-10 bg-amber-200/50 ring-2 ring-amber-500 ring-offset-1",
      )}
      style={{
        left: `${box.x * 100}%`,
        top: `${box.y * 100}%`,
        width: `${box.w * 100}%`,
        height: `${box.h * 100}%`,
      }}
    >
      <span className="absolute top-0 left-0.5 font-sans text-[6px] text-neutral-500 uppercase">
        {label}
      </span>
      <span
        className={cn(
          "truncate font-mono text-[10px] text-blue-900",
          signature && "font-serif text-[14px] italic",
        )}
      >
        {text}
      </span>
    </button>
  );
}

// Zoomed crop of one field's region, for the guided variant.
export function SourceCrop({
  extraction,
  fieldKey,
  unreadable,
}: {
  extraction: Record<string, Extraction> | null;
  fieldKey: string;
  unreadable: boolean;
}) {
  const box = BOXES[fieldKey] ?? { x: 0, y: 0, w: 1, h: 1 };
  const scale = 2.2;
  const cx = box.x + box.w / 2;
  const cy = box.y + box.h / 2;
  return (
    <div className="@container relative h-64 w-full overflow-hidden rounded-md border bg-neutral-100">
      <div
        className="absolute w-full"
        style={{
          transformOrigin: "0 0",
          transform: `translate(${(0.5 - cx * scale) * 100}%, 0) scale(${scale})`,
          top: `calc(128px - ${cy * scale * (11 / 8.5) * 100}cqw)`,
        }}
      >
        <ProofOfLossPage extraction={extraction} highlight={fieldKey} unreadable={unreadable} />
      </div>
    </div>
  );
}
