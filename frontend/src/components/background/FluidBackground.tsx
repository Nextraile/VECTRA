import { motion } from "framer-motion";
import "@/styles/fluid-background.css";

export interface FluidBackgroundTheme {
  baseFrom: string;
  baseTo: string;
  blob1Color: string;
  blob1X: number;
  blob1Y: number;
  blob1Size: number;
  blob2Color: string;
  blob2X: number;
  blob2Y: number;
  blob2Size: number;
  blob3Color: string;
  blob3X: number;
  blob3Y: number;
  blob3Size: number;
  blob4Color: string;
  blob4X: number;
  blob4Y: number;
  blob4Size: number;
  blob5Color: string;
  blob5X: number;
  blob5Y: number;
  blob5Size: number;
  blur: number;
  scale: number;
  speed: number;
  opacity: number;
  saturation: number;
  brightness: number;
  vignette: number;
  grain: number;
}

export const FLUID_BLOB_COUNT = 5;

export function themeToVars(theme: FluidBackgroundTheme): Record<string, string> {
  const vars: Record<string, string> = {
    "--fb-base-from": theme.baseFrom,
    "--fb-base-to": theme.baseTo,
    "--fb-blur": `${theme.blur}px`,
    "--fb-scale": `${theme.scale}`,
    "--fb-speed": `${theme.speed}s`,
    "--fb-opacity": `${theme.opacity}`,
    "--fb-saturation": `${theme.saturation}%`,
    "--fb-brightness": `${theme.brightness}%`,
    "--fb-vignette": `${theme.vignette}`,
    "--fb-grain": `${theme.grain}`,
  };
  for (let i = 1; i <= FLUID_BLOB_COUNT; i++) {
    const p = `blob${i}` as const;
    const t = theme as unknown as Record<string, string | number>;
    vars[`--fb-${i}-color`] = String(t[`${p}Color`]);
    vars[`--fb-${i}-x`] = `${t[`${p}X`]}%`;
    vars[`--fb-${i}-y`] = `${t[`${p}Y`]}%`;
    vars[`--fb-${i}-size`] = `${t[`${p}Size`]}vmax`;
  }
  return vars;
}

export const FLUID_PRESETS: Record<"idle" | "unsure" | "confident", FluidBackgroundTheme> = {
  idle: {
    baseFrom: "#EEF2FF",
    baseTo: "#DCE8FF",
    blob1Color: "#A5B4FC",
    blob1X: 22,
    blob1Y: 28,
    blob1Size: 62,
    blob2Color: "#93C5FD",
    blob2X: 78,
    blob2Y: 30,
    blob2Size: 56,
    blob3Color: "#C4B5FD",
    blob3X: 32,
    blob3Y: 78,
    blob3Size: 54,
    blob4Color: "#FFFFFF",
    blob4X: 66,
    blob4Y: 76,
    blob4Size: 46,
    blob5Color: "#BAE6FD",
    blob5X: 50,
    blob5Y: 50,
    blob5Size: 70,
    blur: 90,
    scale: 1,
    speed: 26,
    opacity: 0.55,
    saturation: 110,
    brightness: 100,
    vignette: 0.1,
    grain: 0.04,
  },
  unsure: {
    baseFrom: "#E7E9F0",
    baseTo: "#D6D9E4",
    blob1Color: "#9CA3AF",
    blob1X: 30,
    blob1Y: 34,
    blob1Size: 58,
    blob2Color: "#A8A29E",
    blob2X: 70,
    blob2Y: 42,
    blob2Size: 52,
    blob3Color: "#CBD5E1",
    blob3X: 40,
    blob3Y: 74,
    blob3Size: 50,
    blob4Color: "#E5E7EB",
    blob4X: 62,
    blob4Y: 68,
    blob4Size: 44,
    blob5Color: "#B6BECB",
    blob5X: 50,
    blob5Y: 50,
    blob5Size: 66,
    blur: 100,
    scale: 1.04,
    speed: 38,
    opacity: 0.4,
    saturation: 45,
    brightness: 98,
    vignette: 0.16,
    grain: 0.05,
  },
  confident: {
    baseFrom: "#E0EAFF",
    baseTo: "#CDE0FF",
    blob1Color: "#6366F1",
    blob1X: 24,
    blob1Y: 26,
    blob1Size: 66,
    blob2Color: "#22D3EE",
    blob2X: 76,
    blob2Y: 28,
    blob2Size: 58,
    blob3Color: "#8B5CF6",
    blob3X: 34,
    blob3Y: 76,
    blob3Size: 58,
    blob4Color: "#FFFFFF",
    blob4X: 68,
    blob4Y: 74,
    blob4Size: 48,
    blob5Color: "#38BDF8",
    blob5X: 50,
    blob5Y: 50,
    blob5Size: 74,
    blur: 78,
    scale: 1.08,
    speed: 16,
    opacity: 0.78,
    saturation: 135,
    brightness: 103,
    vignette: 0.06,
    grain: 0.035,
  },
};

export function FluidBackground({
  theme,
  duration = 1.6,
  className = "",
}: {
  theme: FluidBackgroundTheme;
  duration?: number;
  className?: string;
}) {
  return (
    <motion.div
      aria-hidden
      className={`fluid-bg ${className}`}
      initial={false}
      animate={themeToVars(theme) as unknown as Record<string, string | number>}
      transition={{ duration, ease: "easeInOut" }}
    >
      <div className="fluid-bg__blurs">
        {Array.from({ length: FLUID_BLOB_COUNT }, (_, i) => (
          <span key={i} className="fluid-bg__blob" />
        ))}
      </div>
      <div className="fluid-bg__vignette" />
      <div className="fluid-bg__grain" />
    </motion.div>
  );
}
