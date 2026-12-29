import { cn } from "cn";
import { Check, Info, UserRound } from "lucide-react";
import { Popover } from "radix-ui";
import { useEffect, useSyncExternalStore } from "react";

import { STAFF_ROLES, type StaffRole } from "@/shared/auth";
import type { DevPanelButton, DevTool } from "@/shared/dev-panel";
import { Button } from "@/shared/ui/button";

import type { PersonaSwitch } from "./persona-switch";
import { type Persona, PERSONAS } from "./personas";
import { ROLE_LOOK } from "./role-look";

// null is yourself, who has no role to colour.
function RoleDot({ role }: { role: StaffRole | null }) {
  return (
    <span
      aria-hidden
      className={cn(
        "size-2.5 shrink-0 rounded-full",
        role === null ? "border border-muted-foreground" : ROLE_LOOK[role].dot,
      )}
    />
  );
}

const LEGEND_NAME = "What the colours mean";

// Opens on click, not on hover, so it works by keyboard and touch too. Escape closes only
// this, because Radix gives it to the topmost layer.
function RoleLegend() {
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="icon-xs" aria-label={LEGEND_NAME}>
          <Info aria-hidden />
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={4}
          aria-label={LEGEND_NAME}
          className="z-60 w-60 rounded-md border bg-popover p-3 text-sm text-popover-foreground shadow-lg outline-none"
        >
          <p className="mb-2 font-medium">Colour = role</p>
          <ul className="flex flex-col gap-1.5">
            {[null, ...STAFF_ROLES].map((role) => (
              <li key={role ?? "myself"} className="flex items-center gap-2.5">
                <RoleDot role={role} />
                {role === null ? "Myself: no staff role" : ROLE_LOOK[role].label}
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

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <span>
      {label}: <span className="font-mono text-foreground">{value}</span>
    </span>
  );
}

function PersonaRow({
  persona,
  ownName,
  become,
  isCurrent,
}: {
  // null is yourself: choosing it is the way back.
  persona: Persona | null;
  ownName: string;
  become: PersonaSwitch["become"];
  isCurrent: boolean;
}) {
  return (
    <button
      type="button"
      aria-current={isCurrent}
      disabled={isCurrent}
      onClick={() => {
        become(persona);
      }}
      className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left outline-none hover:bg-accent focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-[current=true]:bg-accent"
    >
      <RoleDot role={persona?.role ?? null} />
      <span className="flex-1">
        <span className="font-medium">{persona?.displayName ?? `Myself (${ownName})`}</span>
        <span className="flex gap-4 text-xs text-muted-foreground">
          <Fact label="Role" value={persona?.role ?? "none"} />
          <Fact label="Region" value={persona?.region ?? "none"} />
        </span>
      </span>
      {isCurrent && <Check className="size-4 shrink-0" aria-hidden />}
    </button>
  );
}

// null while nobody can switch, so the button stays as it is without this tool.
function buttonOf({ ownName, current, status }: PersonaSwitch): DevPanelButton | null {
  const persona = current();
  if (persona === null) {
    return ownName() === null ? null : { label: "Myself" };
  }
  return {
    label: status().kind === "failed" ? `${persona.displayName}: failed` : persona.displayName,
    className: ROLE_LOOK[persona.role].button,
  };
}

// Starts the tab's title with the Persona, and puts the title back for yourself.
function useTabTitle(persona: Persona | null): void {
  useEffect(() => {
    if (persona === null) {
      return undefined;
    }
    const title = document.title;
    document.title = `${persona.displayName} · ${title}`;
    return () => {
      document.title = title;
    };
  }, [persona]);
}

// Instead of the list, for staff who can't switch and for somebody not signed in.
function NoDeveloperLogin() {
  return (
    <p className="text-muted-foreground">
      Only a developer login can use the app as a Persona. Somebody with access to the AWS account
      creates one, with the role <code className="font-mono text-foreground">developer</code>:{" "}
      <code className="font-mono text-foreground">mise run //infra:users:create</code>
    </p>
  );
}

function useCurrent({ onChange, current }: PersonaSwitch): Persona | null {
  return useSyncExternalStore(onChange, current);
}

function PersonaList({
  personaSwitch,
  ownName,
}: {
  personaSwitch: PersonaSwitch;
  ownName: string;
}) {
  const current = useCurrent(personaSwitch);
  return (
    <>
      <div className="mb-1 flex items-center justify-between">
        <span className="text-muted-foreground">Use the app as</span>
        <RoleLegend />
      </div>
      <ul className="-mx-2">
        {[null, ...PERSONAS].map((persona) => (
          <li key={persona?.id ?? "myself"}>
            <PersonaRow
              persona={persona}
              ownName={ownName}
              become={personaSwitch.become}
              isCurrent={persona === current}
            />
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted-foreground">
        {personaSwitch.isImitation
          ? "An imitation with sample data: it proves nothing about the real APIs."
          : "A real test user: the APIs enforce its access."}{" "}
        Switching reloads this tab.
      </p>
    </>
  );
}

// The Dev Panel section that says who you are and makes you somebody else.
export function createPersonaTool(personaSwitch: PersonaSwitch): DevTool {
  const { onChange } = personaSwitch;
  return {
    id: "persona",
    title: "Persona",
    icon: UserRound,
    defaultOpen: true,
    button: { current: () => buttonOf(personaSwitch), onChange },
    // No overlay to see, but mounted while the panel is closed, as the title needs.
    Overlay: function PersonaTabTitle() {
      useTabTitle(useCurrent(personaSwitch));
      return null;
    },
    Body: function PersonaBody() {
      const ownName = useSyncExternalStore(onChange, personaSwitch.ownName);
      return ownName === null ? (
        <NoDeveloperLogin />
      ) : (
        <PersonaList personaSwitch={personaSwitch} ownName={ownName} />
      );
    },
  };
}
