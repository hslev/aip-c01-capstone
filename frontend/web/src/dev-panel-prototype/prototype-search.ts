import { z } from "zod";

// PROTOTYPE (#85), throwaway: branch prototype/app-theme-palette only.
// The Dev Panel shape is settled (#79: side sheet, stacked sections, badge
// button; #82: bottom-left). The axes now are the palette candidate and the
// colour scheme, each a search param so a combination survives reloads.
export const palettes = ["neutral", "tide", "estuary", "ledger"] as const;
export const schemes = ["device", "light", "dark"] as const;

export type Palette = (typeof palettes)[number];
export type Scheme = (typeof schemes)[number];

export const prototypeSearchSchema = z.object({
  palette: z.enum(palettes).optional(),
  scheme: z.enum(schemes).optional(),
});

export const paletteInfo: Record<Palette, { label: string; fonts: string }> = {
  neutral: { label: "Baseline · shadcn neutral", fonts: "System sans + mono" },
  tide: { label: "A · Tide", fonts: "System sans + mono" },
  estuary: { label: "B · Estuary", fonts: "Inter + JetBrains Mono" },
  ledger: { label: "C · Ledger", fonts: "IBM Plex Sans + Plex Mono" },
};

export const schemeLabels: Record<Scheme, string> = {
  device: "Device",
  light: "Light",
  dark: "Dark",
};
