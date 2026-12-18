import { fmtCents } from "../shared";
export const claimLabel = (id: string, c: number): string => `${id}: ${fmtCents(c)}`;
