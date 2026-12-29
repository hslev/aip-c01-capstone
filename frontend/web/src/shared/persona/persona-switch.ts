import { type Persona, PERSONAS } from "./personas";

const STORAGE_KEY = "persona";

export type PersonaSwitch = {
  // Whoever uses the app as no Persona.
  readonly ownName: string;
  // The Persona this tab works as; null is yourself.
  readonly current: () => Persona | null;
  // Calls back when `current` changes without a reload, until the function it returns is called.
  readonly onChange: (listener: () => void) => () => void;
  // Reloads the tab as this Persona, or as yourself. The reload is what clears everything
  // that belongs to whoever you were.
  readonly become: (persona: Persona | null) => void;
  // For signing out: the next sign-in is as yourself.
  readonly forget: () => void;
};

function storedPersona(): Persona | null {
  const id = sessionStorage.getItem(STORAGE_KEY);
  return PERSONAS.find((persona) => persona.id === id) ?? null;
}

function store(persona: Persona | null): void {
  if (persona === null) {
    sessionStorage.removeItem(STORAGE_KEY);
  } else {
    sessionStorage.setItem(STORAGE_KEY, persona.id);
  }
}

// Stores the Persona only as the page really goes away. The browser asks first if a Review
// would be lost, and whoever stays must not turn into the Persona at some later refresh.
function reloadAs(persona: Persona | null, attempt: AbortController): void {
  const { signal } = attempt;
  let hasBegun = false;
  addEventListener(
    "beforeunload",
    () => {
      // The first is this reload's own. Another one means that it was called off.
      if (hasBegun) {
        attempt.abort();
      }
      hasBegun = true;
    },
    { signal },
  );
  addEventListener(
    "pagehide",
    () => {
      store(persona);
    },
    { signal },
  );
  location.reload();
}

// Create one only where switching is allowed: this is all that reads the stored id.
export function createPersonaSwitch({ ownName }: { ownName: string }): PersonaSwitch {
  let current = storedPersona();
  let attempt = new AbortController();
  const listeners = new Set<() => void>();
  return {
    ownName,
    current: () => current,
    onChange: (listener) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    become: (persona) => {
      attempt.abort();
      attempt = new AbortController();
      reloadAs(persona, attempt);
    },
    forget: () => {
      attempt.abort();
      store(null);
      current = null;
      for (const listener of listeners) {
        listener();
      }
    },
  };
}
