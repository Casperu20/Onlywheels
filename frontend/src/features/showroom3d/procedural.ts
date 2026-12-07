import type { WheelStyle } from "@/features/catalog/api";

/** Dimensions (metres) of the code-drawn wheel used when a product has no licensed GLB. No three.js here. */
export interface WheelSpec {
  rimRadius: number;
  rimWidth: number;
  tireOuter: number;
  tireWidth: number;
  spokeStyle: WheelStyle;
  spokes: number;
  spokeWidth: number;
  lugs: number;
  lugCircle: number;
}

export interface WheelSize {
  diameterIn?: number | null;
  widthIn?: string | number | null;
  pcd?: string;
}

export const SPOKE_OPTIONS = [5, 10] as const;
const SPOKE_STYLES: WheelStyle[] = ["five_spoke", "split_spoke", "y_spoke", "multi_spoke", "mesh"];

const INCH = 0.0254;
const DEFAULTS = { diameter: 18, width: 8, lugs: 5, pcdMm: 112 };

function inRange(value: unknown, min: number, max: number, fallback: number) {
  const number = typeof value === "string" ? Number.parseFloat(value) : Number(value);
  return Number.isFinite(number) && number > 0 ? Math.min(max, Math.max(min, number)) : fallback;
}

/** Stable per-product variety: the same slug always gets the same spoke count. */
function hash(seed: string) {
  let h = 2166136261;
  for (const char of seed) h = Math.imul(h ^ char.charCodeAt(0), 16777619);
  return h >>> 0;
}

export function wheelSpec({
  diameterIn,
  widthIn,
  pcd,
  seed,
  style,
}: WheelSize & { seed: string; style?: WheelStyle | "" }): WheelSpec {
  const diameter = inRange(diameterIn, 13, 24, DEFAULTS.diameter);
  const width = inRange(widthIn, 5, 13, DEFAULTS.width);
  const match = /^(\d+)x(\d+(?:\.\d+)?)$/i.exec((pcd ?? "").trim());
  const valid = match && Number(match[1]) >= 3 && Number(match[1]) <= 8;
  const lugs = valid ? Number(match[1]) : DEFAULTS.lugs;
  const pcdMm = valid ? inRange(match[2], 90, 210, DEFAULTS.pcdMm) : DEFAULTS.pcdMm;

  const rimRadius = (diameter * INCH) / 2;
  const rimWidth = width * INCH;
  // Bigger rims usually carry lower-profile tires.
  const sidewall = Math.min(0.12, Math.max(0.06, 0.1 - (diameter - 17) * 0.006));
  const spokeStyle = style || SPOKE_STYLES[hash(seed) % SPOKE_STYLES.length];
  const spokes = spokeStyle === "multi_spoke" || spokeStyle === "mesh" ? 10 : 5;

  return {
    rimRadius,
    rimWidth,
    tireOuter: rimRadius + sidewall,
    tireWidth: rimWidth + 0.025,
    spokeStyle,
    spokes,
    spokeWidth: Math.min(0.045, 0.2 / spokes),
    lugs,
    lugCircle: pcdMm / 2000,
  };
}
