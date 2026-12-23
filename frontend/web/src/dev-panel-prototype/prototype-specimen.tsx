/* oxlint-disable max-lines-per-function -- throwaway prototype (#85), never merged */
// PROTOTYPE (#85), throwaway. The claims page has one outline Button, too little
// to judge a palette. This specimen sits under it with the surfaces the app
// will use: a card, badges, every Button variant, a form with an invalid
// field, a list with hover rows, an alert, mono identifiers and body text.
// Styled with shadcn's own class recipes (Card, Badge, Input, Alert).
import { AlertTriangle, FileText } from "lucide-react";
import { Switch } from "radix-ui";

import { Button } from "@/shared/ui/button";

const badge =
  "inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap";

const input =
  "h-9 w-full min-w-0 rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-xs outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-invalid:border-destructive aria-invalid:ring-destructive/20 dark:bg-input/30";

const rows = [
  { id: "CLM-2026-0142", holder: "R. Varga", amount: "€12,450", status: "Triage" },
  { id: "CLM-2026-0139", holder: "K. Nagy", amount: "€3,180", status: "Awaiting docs" },
  { id: "CLM-2026-0131", holder: "B. Tóth", amount: "€48,900", status: "Escalated" },
];

export function PrototypeSpecimen() {
  return (
    <section className="mt-10 flex flex-col gap-6 border-t border-dashed pt-6">
      <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        Prototype #85 · theme specimen
      </p>

      {/* Card */}
      <div className="flex flex-col gap-4 rounded-xl border bg-card py-5 text-card-foreground shadow-sm">
        <div className="flex items-start justify-between gap-4 px-5">
          <div>
            <h2 className="font-semibold">Ground-floor water damage</h2>
            <p className="text-sm text-muted-foreground">
              <span className="font-mono">CLM-2026-0142</span> · policy{" "}
              <span className="font-mono">POL-88123</span> · reported 12 Dec 2026
            </p>
          </div>
          <div className="flex gap-1.5">
            <span className={`${badge} border-transparent bg-primary text-primary-foreground`}>
              Triage
            </span>
            <span className={`${badge} border-transparent bg-secondary text-secondary-foreground`}>
              Flood zone B
            </span>
            <span className={`${badge} text-foreground`}>Draft</span>
          </div>
        </div>
        <div className="flex flex-col gap-2 px-5 text-sm leading-6">
          <p>
            River overflow on 9 December reached 40&nbsp;cm in the ground floor. The claimant
            reports damaged flooring, a boiler and kitchen units; the surveyor visit is booked.
          </p>
          <p className="flex items-center gap-2 rounded-md bg-muted px-3 py-2 font-mono text-xs text-muted-foreground">
            <FileText className="size-3.5" /> flood-survey.pdf · 2.4 MB · sha256 3f9a…c21e
          </p>
        </div>
        <div className="flex flex-wrap gap-2 border-t px-5 pt-4">
          <Button>Approve payout</Button>
          <Button variant="secondary">Request info</Button>
          <Button variant="outline">Assign</Button>
          <Button variant="ghost">Snooze</Button>
          <Button variant="destructive">Reject</Button>
          <Button variant="link">Open policy</Button>
        </div>
      </div>

      {/* Form + alert */}
      <div className="grid gap-6 sm:grid-cols-2">
        <form className="flex flex-col gap-3" onSubmit={(e) => e.preventDefault()}>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="spec-loss" className="text-sm font-medium">
              Estimated loss (EUR)
            </label>
            <input id="spec-loss" className={input} placeholder="e.g. 12 450" />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="spec-iban" className="text-sm font-medium">
              Payout IBAN
            </label>
            <input id="spec-iban" className={input} defaultValue="HU42 1177" aria-invalid />
            <p className="text-xs text-destructive">IBAN is too short.</p>
          </div>
          <div className="flex items-center justify-between gap-4">
            <label htmlFor="spec-urgent" className="text-sm">
              Mark as urgent
            </label>
            <Switch.Root
              id="spec-urgent"
              defaultChecked
              className="inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-transparent shadow-xs outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 data-[state=checked]:bg-primary data-[state=unchecked]:bg-input"
            >
              <Switch.Thumb className="block size-4 rounded-full bg-background transition-transform data-[state=checked]:translate-x-4" />
            </Switch.Root>
          </div>
        </form>

        <div
          role="alert"
          className="grid grid-cols-[1rem_1fr] gap-x-3 gap-y-0.5 self-start rounded-lg border bg-card px-4 py-3 text-sm text-destructive"
        >
          <AlertTriangle className="size-4 translate-y-0.5" />
          <p className="font-medium">Guardrail blocked a summary</p>
          <p className="col-start-2 text-muted-foreground">
            The model output for <span className="font-mono">doc-7781</span> contained a payout
            instruction and was withheld.
          </p>
        </div>
      </div>

      {/* List */}
      <div className="overflow-hidden rounded-lg border">
        <div className="grid grid-cols-[9rem_1fr_6rem_7rem] bg-muted px-4 py-2 text-xs font-medium text-muted-foreground">
          <span>Claim</span>
          <span>Holder</span>
          <span className="text-right">Amount</span>
          <span className="text-right">Status</span>
        </div>
        {rows.map((r) => (
          <div
            key={r.id}
            className="grid grid-cols-[9rem_1fr_6rem_7rem] border-t px-4 py-2.5 text-sm hover:bg-accent hover:text-accent-foreground"
          >
            <span className="font-mono text-xs leading-5">{r.id}</span>
            <span>{r.holder}</span>
            <span className="text-right tabular-nums">{r.amount}</span>
            <span className="text-right text-muted-foreground">{r.status}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
