/* oxlint-disable max-lines-per-function, max-lines -- throwaway prototype (#85), never merged */
// PROTOTYPE (#85), throwaway. The Appearance Dev Tool: scheme switch, palette
// candidates and the token editor. Edits are CSS variables set on <html> from
// JS (CSSOM, which the CSP allows), held in memory here; the real tool keeps
// them as Dev Settings.
import { useNavigate, useSearch } from "@tanstack/react-router";
import { cn } from "cn";
import { Check, Copy, RotateCcw } from "lucide-react";
import { ToggleGroup } from "radix-ui";
import { useEffect, useState, useSyncExternalStore } from "react";

import { Button } from "@/shared/ui/button";

import {
  formatOklch,
  hexToOklch,
  type Oklch,
  oklchToHex,
  parseOklch,
  splitSchemes,
} from "./prototype-color";
import {
  type Palette,
  paletteInfo,
  palettes,
  type Scheme,
  schemeLabels,
  schemes,
} from "./prototype-search";

export const tokens = [
  "background",
  "foreground",
  "card",
  "card-foreground",
  "popover",
  "popover-foreground",
  "primary",
  "primary-foreground",
  "secondary",
  "secondary-foreground",
  "muted",
  "muted-foreground",
  "accent",
  "accent-foreground",
  "destructive",
  "border",
  "input",
  "ring",
] as const;
type Token = (typeof tokens)[number];

// Literal class names so Tailwind's scanner sees them.
const swatch: Record<Token, string> = {
  background: "bg-background",
  foreground: "bg-foreground",
  card: "bg-card",
  "card-foreground": "bg-card-foreground",
  popover: "bg-popover",
  "popover-foreground": "bg-popover-foreground",
  primary: "bg-primary",
  "primary-foreground": "bg-primary-foreground",
  secondary: "bg-secondary",
  "secondary-foreground": "bg-secondary-foreground",
  muted: "bg-muted",
  "muted-foreground": "bg-muted-foreground",
  accent: "bg-accent",
  "accent-foreground": "bg-accent-foreground",
  destructive: "bg-destructive",
  border: "bg-border",
  input: "bg-input",
  ring: "bg-ring",
};

type Pair = { light: string; dark: string };
type Base = {
  tokens: Partial<Record<Token, Pair>>;
  radius: string;
  fontSans: string;
  fontMono: string;
};
type Edits = Partial<Record<Token, Partial<Pair>>>;
export type ResolvedScheme = keyof Pair;

// The palette block as the stylesheet declares it (after the build's
// light-dark() polyfill), read from the CSSOM: the CSS file stays the source.
function readPalette(palette: Palette): Base | undefined {
  for (const sheet of document.styleSheets) {
    for (const rule of sheet.cssRules) {
      if (rule instanceof CSSStyleRule && rule.selectorText === `[data-palette="${palette}"]`) {
        const get = (name: string) => rule.style.getPropertyValue(name).trim();
        const pairs: Partial<Record<Token, Pair>> = {};
        for (const t of tokens) pairs[t] = splitSchemes(get(`--${t}`));
        return {
          tokens: pairs,
          radius: get("--radius"),
          fontSans: get("--app-font-sans"),
          fontMono: get("--app-font-mono"),
        };
      }
    }
  }
  return undefined;
}

const darkQuery = "(prefers-color-scheme: dark)";
function subscribeDark(onChange: () => void) {
  const media = window.matchMedia(darkQuery);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}

export function useAppearance() {
  const search = useSearch({ from: "__root__" });
  const navigate = useNavigate();
  const palette: Palette = search.palette ?? "neutral";
  const scheme: Scheme = search.scheme ?? "device";
  const osDark = useSyncExternalStore(subscribeDark, () => window.matchMedia(darkQuery).matches);
  const resolved: ResolvedScheme = scheme === "device" ? (osDark ? "dark" : "light") : scheme;

  const [editsByPalette, setEditsByPalette] = useState<Partial<Record<Palette, Edits>>>({});
  const [radiusEdit, setRadiusEdit] = useState<string | undefined>();
  const edits = editsByPalette[palette] ?? {};
  const base = readPalette(palette);

  function set(patch: { palette?: Palette; scheme?: Scheme }) {
    void navigate({ to: ".", search: (prev) => ({ ...prev, ...patch }), replace: true });
  }

  function value(token: Token): Pair {
    const b = base?.tokens[token] ?? { light: "", dark: "" };
    const e = edits[token] ?? {};
    return { light: e.light ?? b.light, dark: e.dark ?? b.dark };
  }

  function edit(token: Token, which: ResolvedScheme, next: string | undefined) {
    setEditsByPalette((prev) => {
      const forPalette = { ...prev[palette] };
      const pair = { ...forPalette[token], [which]: next };
      if (pair.light === undefined && pair.dark === undefined) delete forPalette[token];
      else forPalette[token] = pair;
      return { ...prev, [palette]: forPalette };
    });
  }

  function resetAll() {
    setEditsByPalette((prev) => ({ ...prev, [palette]: {} }));
    setRadiusEdit(undefined);
  }

  // Apply: palette attribute, scheme class, then any edits as inline vars.
  useEffect(() => {
    const html = document.documentElement;
    html.dataset["palette"] = palette;
    html.classList.toggle("light", scheme === "light");
    html.classList.toggle("dark", scheme === "dark");
    for (const token of tokens) {
      const e = edits[token];
      if (e) {
        const v = value(token);
        html.style.setProperty(`--${token}`, `light-dark(${v.light}, ${v.dark})`);
      } else {
        html.style.removeProperty(`--${token}`);
      }
    }
    if (radiusEdit === undefined) html.style.removeProperty("--radius");
    else html.style.setProperty("--radius", radiusEdit);
  });

  const editCount = Object.values(edits).reduce(
    (n, pair) => n + Object.values(pair).filter((v) => v !== undefined).length,
    radiusEdit === undefined ? 0 : 1,
  );

  function exportCss(): string {
    const lines = [
      `/* Exported from the Appearance Dev Tool: ${palette} + ${editCount} edit(s). */`,
      ":root {",
      "  color-scheme: light dark;",
      `  --app-font-sans: ${base?.fontSans ?? ""};`,
      `  --app-font-mono: ${base?.fontMono ?? ""};`,
      `  --radius: ${radiusEdit ?? base?.radius ?? ""};`,
      ...tokens.map((t) => {
        const v = value(t);
        return `  --${t}: light-dark(${v.light}, ${v.dark});`;
      }),
      "}",
    ];
    return lines.join("\n");
  }

  return {
    palette,
    scheme,
    resolved,
    base,
    edits,
    editCount,
    radiusEdit,
    setRadiusEdit,
    value,
    edit,
    resetAll,
    exportCss,
    setPalette: (p: Palette) => set({ palette: p }),
    setScheme: (s: Scheme) => set({ scheme: s }),
  };
}

export type Appearance = ReturnType<typeof useAppearance>;

// ------------------------------------------------------------------- UI bits

function SectionLabel({ children }: { children: string }) {
  return (
    <h3 className="mb-1.5 text-xs font-medium tracking-wide text-muted-foreground uppercase">
      {children}
    </h3>
  );
}

const inputClass =
  "h-7 min-w-0 rounded-md border border-input bg-transparent px-2 font-mono text-xs shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-invalid:border-destructive";

function SchemeSwitch({ a }: { a: Appearance }) {
  return (
    <ToggleGroup.Root
      type="single"
      value={a.scheme}
      onValueChange={(v) => {
        const next = schemes.find((s) => s === v);
        if (next) a.setScheme(next);
      }}
      aria-label="Colour scheme"
      className="inline-flex rounded-md border p-0.5"
    >
      {schemes.map((s) => (
        <ToggleGroup.Item
          key={s}
          value={s}
          className="rounded-sm px-3 py-1 text-sm text-muted-foreground hover:text-foreground data-[state=on]:bg-accent data-[state=on]:text-accent-foreground"
        >
          {schemeLabels[s]}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}

// Each chip carries its own data-palette, so it renders in that palette
// whatever the page is using.
function PalettePicker({ a }: { a: Appearance }) {
  return (
    <div className="grid grid-cols-2 gap-2">
      {palettes.map((p) => (
        <button
          key={p}
          type="button"
          data-palette={p}
          aria-pressed={a.palette === p}
          onClick={() => a.setPalette(p)}
          className={cn(
            "flex flex-col gap-1.5 rounded-(--radius) border bg-background p-2 text-left font-sans text-foreground outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
            a.palette === p && "ring-2 ring-primary",
          )}
        >
          <span className="flex items-center justify-between text-xs font-semibold">
            {paletteInfo[p].label}
            {a.palette === p && <Check className="size-3.5" aria-hidden />}
          </span>
          <span className="flex gap-1">
            {(["primary", "secondary", "accent", "muted", "destructive"] as const).map((t) => (
              <span key={t} className={cn("size-4 rounded-sm border", swatch[t])} />
            ))}
          </span>
          <span className="text-[11px] text-muted-foreground">{paletteInfo[p].fonts}</span>
          <span className="font-mono text-[11px] text-muted-foreground">CLM-0142 · €12,450</span>
        </button>
      ))}
    </div>
  );
}

function TokenRow({ a, token }: { a: Appearance; token: Token }) {
  const current = a.value(token)[a.resolved];
  const [draft, setDraft] = useState(current);
  const parsed = parseOklch(draft);
  const color: Oklch | undefined = parseOklch(current);
  const edited = a.edits[token]?.[a.resolved] !== undefined;

  return (
    <div className="grid grid-cols-[1.25rem_8.5rem_1fr_2rem_1.5rem] items-center gap-1.5 py-1">
      <span className={cn("size-5 rounded-sm border", swatch[token])} aria-hidden />
      <label
        htmlFor={`token-${token}`}
        className={cn("truncate font-mono text-xs", edited && "font-semibold text-primary")}
        title={`--${token}`}
      >
        {edited ? "● " : ""}
        {token}
      </label>
      <input
        id={`token-${token}`}
        value={draft}
        spellCheck={false}
        aria-invalid={parsed === undefined}
        onChange={(e) => {
          setDraft(e.target.value);
          const ok = parseOklch(e.target.value);
          if (ok) a.edit(token, a.resolved, formatOklch(ok));
        }}
        className={inputClass}
      />
      <input
        type="color"
        aria-label={`${token} picker`}
        value={color ? oklchToHex(color) : "#000000"}
        onChange={(e) => {
          const next = formatOklch(hexToOklch(e.target.value, color?.alpha ?? 1));
          setDraft(next);
          a.edit(token, a.resolved, next);
        }}
        className="h-7 w-8 cursor-pointer rounded border bg-transparent p-0.5"
      />
      <button
        type="button"
        aria-label={`Reset ${token}`}
        disabled={!edited}
        onClick={() => {
          a.edit(token, a.resolved, undefined);
          setDraft(a.base?.tokens[token]?.[a.resolved] ?? "");
        }}
        className="rounded p-1 text-muted-foreground hover:bg-accent disabled:opacity-30"
      >
        <RotateCcw className="size-3.5" />
      </button>
    </div>
  );
}

function ExportBox({ a }: { a: Appearance }) {
  const [shown, setShown] = useState(false);
  const [copied, setCopied] = useState(false);
  const css = a.exportCss();
  return (
    <div className="flex flex-col gap-2">
      <div className="flex gap-2">
        <Button size="sm" variant="outline" onClick={() => setShown(!shown)}>
          {shown ? "Hide CSS" : "Show CSS"}
        </Button>
        <Button
          size="sm"
          onClick={() => {
            navigator.clipboard.writeText(css).then(
              () => setCopied(true),
              () => setShown(true),
            );
          }}
        >
          {copied ? <Check /> : <Copy />} Copy CSS block
        </Button>
      </div>
      {shown && (
        <textarea
          readOnly
          aria-label="Exported CSS"
          value={css}
          className="h-48 rounded-md border bg-muted p-2 font-mono text-[11px] leading-4"
        />
      )}
    </div>
  );
}

export function AppearanceTool({ a }: { a: Appearance }) {
  // Remount the rows when the palette, scheme or reset changes their source.
  const [nonce, setNonce] = useState(0);
  const rowKey = `${a.palette}-${a.resolved}-${nonce}`;
  return (
    <div className="flex flex-col gap-4 py-1">
      <section>
        <SectionLabel>Colour scheme</SectionLabel>
        <SchemeSwitch a={a} />
        <p className="mt-1 text-xs text-muted-foreground">
          Showing <strong>{a.resolved}</strong>
          {a.scheme === "device" ? " (from your OS)" : " (override)"}.
        </p>
      </section>

      <section>
        <SectionLabel>Palette</SectionLabel>
        <PalettePicker a={a} />
      </section>

      <section>
        <div className="flex items-baseline justify-between">
          <SectionLabel>Tokens</SectionLabel>
          <button
            type="button"
            disabled={a.editCount === 0}
            onClick={() => {
              a.resetAll();
              setNonce(nonce + 1);
            }}
            className="text-xs text-primary underline-offset-4 hover:underline disabled:opacity-40"
          >
            Reset all ({a.editCount})
          </button>
        </div>
        <p className="mb-1 text-xs text-muted-foreground">
          Editing the <strong>{a.resolved}</strong> values of {paletteInfo[a.palette].label}. Switch
          the scheme to edit the other side.
        </p>
        <div className="grid grid-cols-[1.25rem_8.5rem_1fr_2rem_1.5rem] items-center gap-1.5 py-1">
          <span className="size-5 rounded-(--radius) border bg-primary" aria-hidden />
          <label htmlFor="token-radius" className="font-mono text-xs">
            {a.radiusEdit === undefined ? "" : "● "}radius
          </label>
          <input
            id="token-radius"
            key={rowKey}
            defaultValue={a.radiusEdit ?? a.base?.radius ?? ""}
            onChange={(e) => {
              if (/^[\d.]+(rem|px)$/.test(e.target.value.trim()))
                a.setRadiusEdit(e.target.value.trim());
            }}
            className={inputClass}
          />
          <span />
          <button
            type="button"
            aria-label="Reset radius"
            disabled={a.radiusEdit === undefined}
            onClick={() => {
              a.setRadiusEdit(undefined);
              setNonce(nonce + 1);
            }}
            className="rounded p-1 text-muted-foreground hover:bg-accent disabled:opacity-30"
          >
            <RotateCcw className="size-3.5" />
          </button>
        </div>
        <div className="divide-y divide-border/60">
          {tokens.map((t) => (
            <TokenRow key={`${t}-${rowKey}`} a={a} token={t} />
          ))}
        </div>
      </section>

      <section>
        <SectionLabel>Export</SectionLabel>
        <ExportBox a={a} />
      </section>
    </div>
  );
}
