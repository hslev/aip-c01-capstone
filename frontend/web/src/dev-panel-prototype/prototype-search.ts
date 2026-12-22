import { z } from "zod";

// PROTOTYPE (#79), throwaway: lives on branch prototype/dev-panel-shape only.
// Three independent axes, each a URL search param so a combination is
// shareable and survives reloads and route changes.
export const shapes = ["popover", "sheet", "docked"] as const;
export const navs = ["tabs", "list", "sections"] as const;
export const buttons = ["icon", "badge"] as const;

export type Shape = (typeof shapes)[number];
export type Nav = (typeof navs)[number];
export type ButtonStyle = (typeof buttons)[number];

export const prototypeSearchSchema = z.object({
  variant: z.enum(shapes).optional(),
  nav: z.enum(navs).optional(),
  button: z.enum(buttons).optional(),
});

export type PrototypeSearch = z.infer<typeof prototypeSearchSchema>;

export const shapeLabels: Record<Shape, string> = {
  popover: "A · Popover card",
  sheet: "B · Side sheet",
  docked: "C · Docked card",
};

export const navLabels: Record<Nav, string> = {
  tabs: "Tabs",
  list: "Side list",
  sections: "Stacked sections",
};

export const buttonLabels: Record<ButtonStyle, string> = {
  icon: "Icon only",
  badge: "Icon + env badge",
};
