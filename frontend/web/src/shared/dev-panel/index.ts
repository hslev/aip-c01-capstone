// The Dev Panel's eager interface. The shell is never imported from here: the
// gate loads it as a separate chunk, so prod never downloads it.
export { devPanelEnabled } from "./dev-panel-enabled";
export { DevPanelGate, type DevPanelGateProps } from "./dev-panel-gate";
