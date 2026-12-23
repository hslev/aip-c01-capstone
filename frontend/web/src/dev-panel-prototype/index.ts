// PROTOTYPE (#79, #85), throwaway: branch prototype/app-theme-palette only.
// The palette CSS is imported here, by the prototype only; the real Appearance
// tool imports it from its lazy chunk so prod never downloads it.
import "./prototype-palettes.css";

export { PrototypeDevPanel } from "./prototype-dev-panel";
export { prototypeSearchSchema } from "./prototype-search";
export { PrototypeSpecimen } from "./prototype-specimen";
