---
name: dev-ui-bottom-right-toasts-top-right
description: Read before placing the Dev Panel or any other developer-only UI, or setting where toasts appear.
type: frontend
kind: rule
scope: [frontend/web/src/*]
---

# Developer UI sits bottom-right; app toasts move top-right

## Context

The Dev Panel's collapsed button needs one fixed corner. [Grilling: Dev Panel accessibility and placement](https://github.com/hslev/aip-c01-capstone/issues/82) first chose bottom-left, to stay clear of sonner's toasts (bottom-right by default) and of right-aligned primary actions. But developers look for dev tools bottom-right (TanStack Query Devtools, the Vercel toolbar), so a button on the left looks like part of the app.

## Decision

Developer-only UI owns the bottom-right corner. That covers the Dev Panel's collapsed button and the side sheet it opens, which slides in from the right with shadcn's default motion. The corner is the same at every viewport and on every route. No other UI may use it: the app's toasts go to the top-right in every environment, so a toast's position doesn't change between `local`, `dev` and `prod` even though `prod` has no Dev Panel. The stacking order is unchanged: the button is `z-40`, so app dialogs and toasts cover it, and the open sheet and its overlay are `z-50`.

## Rules

- `dev-ui-bottom-right`

## Considered Options

- **Bottom-left:** the first choice, dropped. It clears toasts and right-aligned actions, but developers don't look there for dev tools.
- **Bottom-right, toasts left at sonner's default:** the button and the toasts would fight over one corner, and the toasts would cover the button whenever one is showing.
- **A draggable button or a Dev Setting for the corner:** extra code and state for a cosmetic choice.

## Consequences

- In `local` and `dev`, a right-aligned action near the bottom of the viewport (a sticky form footer, for example) can sit under the collapsed button. The button is small and only developers see it, and dialogs stack above it.
- Whoever adds sonner sets `position="top-right"` on `<Toaster>`, and reviews hold them to `dev-ui-bottom-right`.
