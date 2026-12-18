import { useEffect, useState } from "react";
import {
  FluidBackground,
  FLUID_BLOB_COUNT,
  FLUID_PRESETS,
  type FluidBackgroundTheme,
} from "@/components/background/FluidBackground";

type Preset = keyof typeof FLUID_PRESETS;

const STORAGE_KEY = "vectra:fluid-lab:css";

interface SavedLab {
  theme: FluidBackgroundTheme;
  preset: Preset | null;
  duration: number;
}

function loadSaved(): SavedLab | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<SavedLab>;
    if (!parsed.theme) return null;
    return {
      theme: { ...FLUID_PRESETS.idle, ...parsed.theme },
      preset: parsed.preset ?? null,
      duration: typeof parsed.duration === "number" ? parsed.duration : 1.6,
    };
  } catch {
    return null;
  }
}

const NUMERIC_FIELDS: { key: keyof FluidBackgroundTheme; min: number; max: number; step: number }[] = [
  ...Array.from({ length: FLUID_BLOB_COUNT }, (_, i) => {
    const n = i + 1;
    return [
      { key: `blob${n}X` as keyof FluidBackgroundTheme, min: 0, max: 100, step: 1 },
      { key: `blob${n}Y` as keyof FluidBackgroundTheme, min: 0, max: 100, step: 1 },
      { key: `blob${n}Size` as keyof FluidBackgroundTheme, min: 10, max: 120, step: 1 },
    ];
  }).flat(),
  { key: "blur", min: 0, max: 160, step: 1 },
  { key: "scale", min: 0.4, max: 2, step: 0.01 },
  { key: "speed", min: 4, max: 60, step: 1 },
  { key: "opacity", min: 0, max: 1, step: 0.01 },
  { key: "saturation", min: 0, max: 200, step: 1 },
  { key: "brightness", min: 60, max: 130, step: 1 },
  { key: "vignette", min: 0, max: 0.8, step: 0.01 },
  { key: "grain", min: 0, max: 0.25, step: 0.005 },
];

const COLOR_FIELDS: (keyof FluidBackgroundTheme)[] = [
  "baseFrom",
  "baseTo",
  ...Array.from({ length: FLUID_BLOB_COUNT }, (_, i) => `blob${i + 1}Color` as keyof FluidBackgroundTheme),
];

export default function BackgroundLab() {
  const [initial] = useState(loadSaved);
  const [preset, setPreset] = useState<Preset | null>(initial?.preset ?? "idle");
  const [theme, setTheme] = useState<FluidBackgroundTheme>(initial?.theme ?? FLUID_PRESETS.idle);
  const [duration, setDuration] = useState(initial?.duration ?? 1.6);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ theme, preset, duration }));
    } catch {
      /* private mode / quota: just skip persistence */
    }
  }, [theme, preset, duration]);

  const applyPreset = (p: Preset) => {
    setPreset(p);
    setTheme(FLUID_PRESETS[p]);
  };

  const set = (key: keyof FluidBackgroundTheme, value: string | number) => {
    setPreset(null);
    setTheme((t) => ({ ...t, [key]: value }));
  };

  const copyJson = () => {
    void navigator.clipboard?.writeText(JSON.stringify(theme, null, 2));
  };

  return (
    <div className="relative min-h-screen">
      <FluidBackground theme={theme} duration={duration} />

      <aside className="fixed top-4 right-4 bottom-4 z-10 w-[340px] overflow-y-auto rounded-2xl border border-black/10 bg-white/70 p-4 font-mono text-[11px] text-slate-900 shadow-xl backdrop-blur-xl">
        <div className="mb-3 flex items-center justify-between">
          <span className="text-[10px] font-semibold tracking-[0.2em]">FLUID BACKGROUND LAB</span>
          <button onClick={copyJson} className="rounded-md bg-slate-900 px-2 py-1 text-[10px] text-white">
            copy JSON
          </button>
        </div>

        <div className="mb-4 grid grid-cols-3 gap-1.5">
          {(Object.keys(FLUID_PRESETS) as Preset[]).map((p) => (
            <button
              key={p}
              onClick={() => applyPreset(p)}
              className={`rounded-lg px-2 py-2 text-[10px] font-semibold uppercase tracking-wider ${
                preset === p ? "bg-slate-900 text-white" : "bg-slate-200/70 text-slate-700"
              }`}
            >
              {p}
            </button>
          ))}
        </div>

        <details open className="mb-3">
          <summary className="mb-2 cursor-pointer text-[10px] font-semibold tracking-[0.15em] text-slate-500">
            COLORS
          </summary>
          <div className="grid grid-cols-2 gap-1.5">
            {COLOR_FIELDS.map((k) => (
              <label key={k} className="flex items-center gap-2">
                <input
                  type="color"
                  value={String(theme[k])}
                  onChange={(e) => set(k, e.target.value)}
                  className="h-5 w-6 shrink-0 cursor-pointer rounded border-0 bg-transparent p-0"
                />
                <span className="truncate text-[10px] text-slate-600">{k}</span>
              </label>
            ))}
          </div>
        </details>

        <details open className="mb-3">
          <summary className="mb-2 cursor-pointer text-[10px] font-semibold tracking-[0.15em] text-slate-500">
            MOTION + ATMOSPHERE
          </summary>
          <label className="mb-2 flex items-center gap-2">
            <span className="w-20 text-[10px] text-slate-600">tween {duration.toFixed(2)}s</span>
            <input
              type="range"
              min={0.2}
              max={4}
              step={0.1}
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
              className="flex-1"
            />
          </label>
          {NUMERIC_FIELDS.map(({ key, min, max, step }) => (
            <label key={key} className="mb-1.5 flex items-center gap-2">
              <span className="w-20 shrink-0 text-[10px] text-slate-600">{key}</span>
              <input
                type="range"
                min={min}
                max={max}
                step={step}
                value={Number(theme[key])}
                onChange={(e) => set(key, Number(e.target.value))}
                className="min-w-0 flex-1"
              />
              <span className="w-9 shrink-0 text-right text-[10px] tabular-nums text-slate-500">
                {Number(theme[key])}
              </span>
            </label>
          ))}
        </details>
      </aside>
    </div>
  );
}
