import { Check, UserRound } from "lucide-react";
import { useSyncExternalStore } from "react";

import type { DevTool } from "@/shared/dev-panel";

import type { PersonaSwitch } from "./persona-switch";
import { type Persona, PERSONAS } from "./personas";

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <span>
      {label}: <span className="font-mono text-foreground">{value}</span>
    </span>
  );
}

function PersonaRow({
  persona,
  personaSwitch: { ownName, become },
  isCurrent,
}: {
  // null is yourself: choosing it is the way back.
  persona: Persona | null;
  personaSwitch: PersonaSwitch;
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

// The Dev Panel section that says who you are and makes you somebody else.
export function createPersonaTool(personaSwitch: PersonaSwitch): DevTool {
  return {
    id: "persona",
    title: "Persona",
    icon: UserRound,
    defaultOpen: true,
    Body: function PersonaBody() {
      const current = useSyncExternalStore(personaSwitch.onChange, personaSwitch.current);
      return (
        <>
          <ul className="-mx-2">
            {[null, ...PERSONAS].map((persona) => (
              <li key={persona?.id ?? "myself"}>
                <PersonaRow
                  persona={persona}
                  personaSwitch={personaSwitch}
                  isCurrent={persona === current}
                />
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted-foreground">
            An imitation with sample data: it proves nothing about the real APIs. Switching reloads
            this tab.
          </p>
        </>
      );
    },
  };
}
