export type PlantedStatus = "open" | "settled";

export function plantedLabel(status: PlantedStatus): string {
  switch (status) {
    case "open":
      return "Open";
  }
  return "Unknown";
}
