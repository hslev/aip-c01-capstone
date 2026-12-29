// PROTOTYPE (#138), throwaway. The prototype bar, and the screens while dev gets a token.
import { type ReactNode, useEffect, useState } from "react";

import { Button } from "@/shared/ui/button";

import { type Axis, axes, become, current, hasFailed, isDev, proto, setAxis } from "./persona";

if (current !== null) {
  document.title = `${current.name} · ${document.title}`;
}

export function PersonaStart({ children }: { children: ReactNode }) {
  const mustWait = isDev && current !== null;
  const [isWaiting, setIsWaiting] = useState(mustWait);
  useEffect(() => {
    const timer = setTimeout(() => {
      setIsWaiting(false);
    }, 900);
    return () => {
      clearTimeout(timer);
    };
  }, []);
  if (isWaiting) {
    return <output className="block p-6">Signing in as {current?.name}…</output>;
  }
  if (hasFailed) {
    return (
      <main className="mx-auto flex max-w-4xl flex-col items-start gap-4 p-6">
        <h1 className="text-2xl font-semibold">Couldn&apos;t sign in as {current?.name}</h1>
        <p role="alert">
          The Persona token service didn&apos;t answer. If this Persona is new, run{" "}
          <code className="text-sm">mise run //infra:users:personas</code> first.
        </p>
        <div className="flex gap-2">
          <Button
            onClick={() => {
              location.reload();
            }}
          >
            Try again
          </Button>
          <Button
            variant="outline"
            onClick={() => {
              become(null);
            }}
          >
            Back to myself
          </Button>
        </div>
      </main>
    );
  }
  return children;
}

const names: Record<string, string> = {
  A: "A · On the Dev Panel button",
  B: "B · Own button with a menu",
  C: "C · Frame round the page",
};

function cycle(step: number) {
  const at = axes.variant.findIndex((v) => v === proto.variant);
  setAxis("variant", axes.variant[(at + step + axes.variant.length) % axes.variant.length] ?? "A");
}

function Toggle({ axis }: { axis: Axis }) {
  const values: readonly string[] = axes[axis];
  const value = proto[axis];
  return (
    <button
      type="button"
      className="rounded bg-white/15 px-2 py-1 hover:bg-white/30"
      onClick={() => {
        setAxis(axis, values.find((v) => v !== value) ?? value);
      }}
    >
      {axis}: <strong>{value}</strong>
    </button>
  );
}

export function PrototypeBar() {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.closest("input, textarea, select, [contenteditable], [role=menu]") !== null) {
        return;
      }
      if (event.key === "ArrowLeft") cycle(-1);
      if (event.key === "ArrowRight") cycle(1);
    };
    addEventListener("keydown", onKey);
    return () => {
      removeEventListener("keydown", onKey);
    };
  }, []);
  return (
    <div className="fixed bottom-4 left-4 z-60 flex max-w-[55vw] flex-wrap items-center gap-2 rounded-lg bg-fuchsia-800 px-3 py-2 text-xs text-white shadow-xl">
      <span className="font-semibold">PROTOTYPE</span>
      <button
        type="button"
        aria-label="Previous variant"
        className="px-1.5"
        onClick={() => {
          cycle(-1);
        }}
      >
        ←
      </button>
      <span className="min-w-44 text-center">{names[proto.variant]}</span>
      <button
        type="button"
        aria-label="Next variant"
        className="px-1.5"
        onClick={() => {
          cycle(1);
        }}
      >
        →
      </button>
      <Toggle axis="env" />
      {isDev && <Toggle axis="login" />}
      {isDev && <Toggle axis="service" />}
    </div>
  );
}
