// PROTOTYPE (#138), throwaway. The Persona section and the closed-panel signal, per variant.
import { cn } from "cn";
import { Check, ChevronUp, Info, UserRound } from "lucide-react";
import { DropdownMenu, Popover } from "radix-ui";
import { useState } from "react";

import { Button } from "@/shared/ui/button";
import { NativeSelect } from "@/shared/ui/native-select";

import {
  become,
  current,
  hasFailed,
  isDev,
  maySwitch,
  ownName,
  type Persona,
  personas,
  proto,
  roleColour,
} from "./persona";

const label = current === null ? "Myself" : `${current.name}${hasFailed ? ": failed" : ""}`;

function Dot({ role }: { role: keyof typeof roleColour | null }) {
  return (
    <span
      aria-hidden
      className={cn(
        "size-2.5 shrink-0 rounded-full",
        role === null ? "border border-muted-foreground" : roleColour[role].dot,
      )}
    />
  );
}

function Footnote() {
  return (
    <p className="mt-3 text-xs text-muted-foreground">
      {isDev
        ? "A real test user: the APIs enforce its access. Switching reloads this tab."
        : "An imitation with sample data: it proves nothing about the real APIs. Switching reloads this tab."}
    </p>
  );
}

function NotAllowed() {
  return (
    <p>
      You are signed in as {ownName}, which isn&apos;t a developer login, so you can&apos;t switch.
      Create one with <code className="text-xs">mise run //infra:users:create</code>, then sign in
      with it.
    </p>
  );
}

const legend = [
  { role: null, text: "Myself: no staff role" },
  { role: "adjuster", text: "Adjuster" },
  { role: "claims-supervisor", text: "Claims Supervisor" },
  { role: "analyst", text: "Analyst" },
  { role: "admin", text: "Admin" },
] as const;

// Opens on click, not on hover, so it also works by keyboard and touch.
function ColourInfo() {
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon-xs" aria-label="What the colours mean">
          <Info aria-hidden />
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={4}
          aria-label="What the colours mean"
          className="z-60 w-60 rounded-md border bg-popover p-3 text-sm text-popover-foreground shadow-lg outline-none"
        >
          <p className="mb-2 font-medium">Colour = role</p>
          <ul className="flex flex-col gap-1.5">
            {legend.map(({ role, text }) => (
              <li key={text} className="flex items-center gap-2.5">
                <Dot role={role} />
                {text}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted-foreground">
            The Dev Panel button takes the colour of the current Persona. Region has no colour.
          </p>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

// A: every Persona is a row; one click switches. "Myself" is simply the first row.
function RowA({ persona }: { persona: Persona | null }) {
  const isCurrent = persona?.id === current?.id;
  return (
    <button
      type="button"
      aria-pressed={isCurrent}
      disabled={isCurrent}
      onClick={() => {
        become(persona?.id ?? null);
      }}
      className={cn(
        "flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
        isCurrent ? "bg-accent" : "hover:bg-accent",
      )}
    >
      <Dot role={persona?.role ?? null} />
      <span className="flex-1">
        <span className="font-medium">{persona?.name ?? `Myself (${ownName})`}</span>
        <span className="flex gap-4 text-xs text-muted-foreground">
          <span>
            Role: <span className="font-mono text-foreground">{persona?.role ?? "none"}</span>
          </span>
          <span>
            Region: <span className="font-mono text-foreground">{persona?.region ?? "none"}</span>
          </span>
        </span>
      </span>
      {isCurrent && <Check className="size-4" aria-label="current" />}
    </button>
  );
}

function BodyA() {
  return (
    <>
      <div className="mb-1 flex items-center justify-between">
        <span className="text-muted-foreground">Use the app as</span>
        <ColourInfo />
      </div>
      <ul className="-mx-2">
        {[null, ...personas].map((persona) => (
          <li key={persona?.id ?? "myself"}>
            <RowA persona={persona} />
          </li>
        ))}
      </ul>
      <Footnote />
    </>
  );
}

// B: the switching happens in the menu of the pill, so the section only explains who you are.
function BodyB() {
  return (
    <>
      <dl className="grid grid-cols-[6rem_1fr] gap-y-1.5">
        <dt className="text-muted-foreground">Persona</dt>
        <dd className="font-medium">{label}</dd>
        <dt className="text-muted-foreground">Role</dt>
        <dd className="font-mono text-xs leading-5">{current?.role ?? "none"}</dd>
        <dt className="text-muted-foreground">Region</dt>
        <dd className="font-mono text-xs leading-5">{current?.region ?? "none"}</dd>
        <dt className="text-muted-foreground">Signed in as</dt>
        <dd>{ownName}</dd>
      </dl>
      <p className="mt-3 text-xs">Switch with the Persona button beside the Dev Panel button.</p>
      <Footnote />
    </>
  );
}

// C: a small form. Choose, see what you will get, then switch.
function BodyC() {
  const [chosen, setChosen] = useState(current?.id ?? "");
  const persona = personas.find(({ id }) => id === chosen);
  return (
    <div className="flex flex-col gap-3">
      <label className="flex flex-col gap-1.5">
        Use the app as
        <NativeSelect
          value={chosen}
          onChange={(event) => {
            setChosen(event.target.value);
          }}
        >
          <option value="">Myself ({ownName})</option>
          {personas.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </NativeSelect>
      </label>
      <p className="font-mono text-xs text-muted-foreground">
        role {persona?.role ?? "none"} · region {persona?.region ?? "none"}
      </p>
      <div className="flex gap-2">
        <Button
          size="sm"
          disabled={chosen === (current?.id ?? "")}
          onClick={() => {
            become(chosen === "" ? null : chosen);
          }}
        >
          Switch
        </Button>
        {current !== null && (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              become(null);
            }}
          >
            Back to myself
          </Button>
        )}
      </div>
      <Footnote />
    </div>
  );
}

function PersonaBody() {
  if (!maySwitch) {
    return <NotAllowed />;
  }
  return proto.variant === "A" ? <BodyA /> : proto.variant === "B" ? <BodyB /> : <BodyC />;
}

export const personaTool = {
  id: "persona",
  title: "Persona",
  icon: UserRound,
  defaultOpen: true,
  Body: PersonaBody,
  Overlay: PersonaFrame,
};

// A: the Dev Panel button itself carries the name and the colour of the role.
export const buttonLabel = proto.variant === "A" && maySwitch ? label : null;
export const buttonColour =
  proto.variant === "A" && current !== null ? roleColour[current.role].solid : "";

// B: a pill of its own, with the menu that switches.
export function PersonaPill() {
  if (proto.variant !== "B" || !maySwitch) {
    return null;
  }
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger
        className={cn(
          "flex h-9 items-center gap-2 rounded-full border px-3 text-xs font-medium shadow-lg outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
          current === null ? "bg-background hover:bg-accent" : roleColour[current.role].solid,
        )}
      >
        <UserRound className="size-4" aria-hidden />
        <span className="sr-only">Persona:</span>
        {label}
        <ChevronUp className="size-3.5" aria-hidden />
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          side="top"
          align="end"
          sideOffset={8}
          className="z-50 min-w-56 rounded-md border bg-popover p-1 text-sm text-popover-foreground shadow-lg"
        >
          <DropdownMenu.RadioGroup value={current?.id ?? ""}>
            {personas.map(({ id, name, role }) => (
              <DropdownMenu.RadioItem
                key={id}
                value={id}
                onSelect={() => {
                  become(id);
                }}
                className="flex items-center gap-2.5 rounded-sm px-2 py-1.5 outline-none data-highlighted:bg-accent data-[state=checked]:font-medium"
              >
                <Dot role={role} />
                <span className="flex-1">{name}</span>
                <DropdownMenu.ItemIndicator>
                  <Check className="size-4" />
                </DropdownMenu.ItemIndicator>
              </DropdownMenu.RadioItem>
            ))}
          </DropdownMenu.RadioGroup>
          <DropdownMenu.Separator className="my-1 h-px bg-border" />
          <DropdownMenu.Item
            disabled={current === null}
            onSelect={() => {
              become(null);
            }}
            className="rounded-sm px-2 py-1.5 outline-none data-disabled:opacity-50 data-highlighted:bg-accent"
          >
            Back to myself
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

// C: a frame round the whole page, with a tag. As yourself there is nothing to see.
function PersonaFrame() {
  if (proto.variant !== "C" || current === null) {
    return null;
  }
  const colour = roleColour[current.role];
  return (
    <>
      <div
        aria-hidden
        className={cn("pointer-events-none fixed inset-0 z-30 border-4", colour.border)}
      />
      <div
        className={cn(
          "fixed right-4 bottom-16 z-40 flex items-center gap-3 rounded-md px-3 py-1.5 text-xs shadow-lg",
          colour.solid,
        )}
      >
        <span>
          You are <strong>{label}</strong>
        </span>
        <button
          type="button"
          className="underline underline-offset-2"
          onClick={() => {
            become(null);
          }}
        >
          Back to myself
        </button>
      </div>
    </>
  );
}
