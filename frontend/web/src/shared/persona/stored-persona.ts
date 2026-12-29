import { type Persona, PERSONAS } from "./personas";

const STORAGE_KEY = "persona";

export type StoredPersona = {
  // Whom this page was loaded as; null is yourself.
  readonly persona: Persona | null;
  // Reloads the tab as this Persona, or as yourself. The reload is what clears everything
  // that belongs to whoever you were.
  readonly become: (persona: Persona | null) => void;
  // The next load is as yourself.
  readonly clear: () => void;
};

function read(): Persona | null {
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

// The Persona this tab has chosen, by its id alone. Create it only where switching is
// allowed: this is all that reads the id.
export function readStoredPersona(): StoredPersona {
  let attempt = new AbortController();
  return {
    persona: read(),
    become: (persona) => {
      attempt.abort();
      attempt = new AbortController();
      reloadAs(persona, attempt);
    },
    clear: () => {
      attempt.abort();
      store(null);
    },
  };
}
