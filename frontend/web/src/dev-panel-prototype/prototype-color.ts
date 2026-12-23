// PROTOTYPE (#85), throwaway. oklch <-> hex for the token editor's native
// colour picker, after Björn Ottosson's OKLab matrices. The picker is sRGB
// hex only, so out-of-gamut colours clamp and alpha is carried separately.

export type Oklch = { l: number; c: number; h: number; alpha: number };

const OKLCH_RE =
  /^oklch\(\s*([\d.]+)(%?)\s+([\d.]+)(%?)\s+([\d.]+)(?:deg)?\s*(?:\/\s*([\d.]+)(%?))?\s*\)$/;

function num(raw: string | undefined, percent: string | undefined, scale: number): number {
  const value = Number(raw ?? "0");
  return percent === "%" ? (value / 100) * scale : value;
}

export function parseOklch(text: string): Oklch | undefined {
  const match = OKLCH_RE.exec(text.trim());
  if (!match) return undefined;
  const [, l, lp, c, cp, h, a, ap] = match;
  return {
    l: num(l, lp, 1),
    c: num(c, cp, 0.4),
    h: Number(h),
    alpha: a === undefined ? 1 : num(a, ap, 1),
  };
}

function round(value: number, digits: number): number {
  const f = 10 ** digits;
  return Math.round(value * f) / f;
}

export function formatOklch({ l, c, h, alpha }: Oklch): string {
  const base = `${round(l, 3)} ${round(c, 3)} ${round(h, 1)}`;
  return alpha < 1 ? `oklch(${base} / ${round(alpha * 100, 0)}%)` : `oklch(${base})`;
}

// "light-dark(A, B)" or Lightning CSS's polyfill "var(--lightningcss-light,A)
// var(--lightningcss-dark,B)": the first oklch() is light, the second dark.
export function splitSchemes(value: string): { light: string; dark: string } {
  const found = value.match(/oklch\([^)]*\)/g) ?? [];
  const light = found[0] ?? value.trim();
  return { light, dark: found[1] ?? light };
}

const toLinear = (x: number) => (x <= 0.040_45 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4);
const toGamma = (x: number) => (x <= 0.003_130_8 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - 0.055);
const clamp01 = (x: number) => Math.min(1, Math.max(0, x));

export function oklchToHex({ l, c, h }: Oklch): string {
  const rad = (h * Math.PI) / 180;
  const a = c * Math.cos(rad);
  const b = c * Math.sin(rad);
  const l3 = (l + 0.396_337_777_4 * a + 0.215_803_757_3 * b) ** 3;
  const m3 = (l - 0.105_561_345_8 * a - 0.063_854_172_8 * b) ** 3;
  const s3 = (l - 0.089_484_177_5 * a - 1.291_485_548 * b) ** 3;
  const rgb = [
    4.076_741_662_1 * l3 - 3.307_711_591_3 * m3 + 0.230_969_929_2 * s3,
    -1.268_438_004_6 * l3 + 2.609_757_401_1 * m3 - 0.341_319_396_5 * s3,
    -0.004_196_086_3 * l3 - 0.703_418_614_7 * m3 + 1.707_614_701 * s3,
  ];
  return `#${rgb
    .map((x) =>
      Math.round(clamp01(toGamma(x)) * 255)
        .toString(16)
        .padStart(2, "0"),
    )
    .join("")}`;
}

export function hexToOklch(hex: string, alpha = 1): Oklch {
  const [r, g, b] = [1, 3, 5].map((i) => toLinear(Number.parseInt(hex.slice(i, i + 2), 16) / 255));
  const lr = r ?? 0;
  const lg = g ?? 0;
  const lb = b ?? 0;
  const l = Math.cbrt(0.412_221_470_8 * lr + 0.536_332_536_3 * lg + 0.051_445_992_9 * lb);
  const m = Math.cbrt(0.211_903_498_2 * lr + 0.680_699_545_1 * lg + 0.107_396_956_6 * lb);
  const s = Math.cbrt(0.088_302_461_9 * lr + 0.281_718_837_6 * lg + 0.629_978_700_5 * lb);
  const L = 0.210_454_255_3 * l + 0.793_617_785 * m - 0.004_072_046_8 * s;
  const A = 1.977_998_495_1 * l - 2.428_592_205 * m + 0.450_593_709_9 * s;
  const B = 0.025_904_037_1 * l + 0.782_771_766_2 * m - 0.808_675_766 * s;
  const c = Math.hypot(A, B);
  const h = c < 0.000_2 ? 0 : ((Math.atan2(B, A) * 180) / Math.PI + 360) % 360;
  return { l: L, c, h, alpha };
}
