// PROTOTYPE (#138), throwaway: lives on branch prototype/persona-dev-tool only.
// Question: what does the Persona section look like, and how does a developer see
// which Persona they are with the panel closed? Three variants on the real app.
// Everything is faked: no Cognito, no token service, "dev" is only pretended.

export type Persona = {
  id: string;
  name: string;
  role: "adjuster" | "claims-supervisor" | "analyst" | "admin";
  region: "FL" | "TX";
};

export const personas: readonly Persona[] = [
  { id: "adjuster-fl", name: "Adjuster (FL)", role: "adjuster", region: "FL" },
  { id: "adjuster-tx", name: "Adjuster (TX)", role: "adjuster", region: "TX" },
  { id: "supervisor-fl", name: "Claims Supervisor (FL)", role: "claims-supervisor", region: "FL" },
  { id: "analyst", name: "Analyst", role: "analyst", region: "FL" },
  { id: "admin", name: "Admin", role: "admin", region: "FL" },
];

export const roleColour: Record<Persona["role"], { solid: string; border: string; dot: string }> = {
  adjuster: {
    solid: "bg-sky-700 text-white hover:bg-sky-800",
    border: "border-sky-600",
    dot: "bg-sky-600",
  },
  "claims-supervisor": {
    solid: "bg-violet-700 text-white hover:bg-violet-800",
    border: "border-violet-600",
    dot: "bg-violet-600",
  },
  analyst: {
    solid: "bg-emerald-700 text-white hover:bg-emerald-800",
    border: "border-emerald-600",
    dot: "bg-emerald-600",
  },
  admin: {
    solid: "bg-rose-700 text-white hover:bg-rose-800",
    border: "border-rose-600",
    dot: "bg-rose-600",
  },
};

// The switches of the prototype bar; a link may preset them (?variant=B&env=dev).
export const axes = {
  variant: ["A", "B", "C"],
  env: ["local", "dev"],
  service: ["ok", "failing"],
  login: ["developer", "staff"],
} as const;
export type Axis = keyof typeof axes;

const KEY = "persona-prototype:";
const url = new URL(location.href);
for (const key of [...Object.keys(axes), "persona"]) {
  const preset = url.searchParams.get(key);
  if (preset !== null) {
    sessionStorage.setItem(KEY + key, preset);
    url.searchParams.delete(key);
  }
}
// The router must not see them, and a later switch must not be overridden by them.
history.replaceState(history.state, "", url);

function read(axis: Axis): string {
  const stored = sessionStorage.getItem(KEY + axis);
  const values: readonly string[] = axes[axis];
  return stored !== null && values.includes(stored) ? stored : (values[0] ?? "");
}

export const proto = {
  variant: read("variant"),
  env: read("env") as "local" | "dev",
  service: read("service"),
  login: read("login"),
};
export const isDev = proto.env === "dev";
// In deployed dev, a normal staff login may not switch.
export const maySwitch = !isDev || proto.login === "developer";
export const current: Persona | null = maySwitch
  ? (personas.find(({ id }) => id === sessionStorage.getItem(`${KEY}persona`)) ?? null)
  : null;
export const hasFailed = isDev && current !== null && proto.service === "failing";
export const ownName = isDev
  ? proto.login === "developer"
    ? "Sam Rivera"
    : "Alex Morgan"
  : "Developer";

export function setAxis(axis: Axis, value: string): void {
  sessionStorage.setItem(KEY + axis, value);
  location.reload();
}
export function become(id: string | null): void {
  if (id === null) {
    sessionStorage.removeItem(`${KEY}persona`);
  } else {
    sessionStorage.setItem(`${KEY}persona`, id);
  }
  location.reload();
}
export function forget(): void {
  sessionStorage.removeItem(`${KEY}persona`);
}
