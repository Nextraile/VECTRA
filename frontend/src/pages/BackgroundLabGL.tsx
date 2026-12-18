import { useEffect, useState } from "react";
import {
  FluidBackgroundGL,
  GL_PRESETS,
  type FluidGLTheme,
} from "@/components/background/FluidBackgroundGL";

type Preset = keyof typeof GL_PRESETS;

const SLIDERS: { key: keyof FluidGLTheme; min: number; max: number; step: number }[] = [
  { key: "scale", min: 0.4, max: 8, step: 0.05 },
  { key: "warp", min: 0, max: 4, step: 0.05 },
  { key: "speed", min: 0, max: 1.5, step: 0.01 },
  { key: "detail", min: 0.2, max: 2, step: 0.05 },
  { key: "contrast", min: 0.5, max: 2, step: 0.01 },
  { key: "saturation", min: 0, max: 1.8, step: 0.01 },
  { key: "vignette", min: 0, max: 0.8, step: 0.01 },
  { key: "grain", min: 0, max: 0.12, step: 0.002 },
  { key: "blur", min: 0, max: 1, step: 0.01 },
];

const COLORS: (keyof FluidGLTheme)[] = ["col1", "col2", "col3", "col4"];

const STORAGE_KEY = "vectra:fluid-lab:gl";

type Slots = Record<Preset, FluidGLTheme>;

interface SavedLab {
  slots: Slots;
  active: Preset;
  duration: number;
}

const defaultSlots = (): Slots => ({
  idle: { ...GL_PRESETS.idle },
  unsure: { ...GL_PRESETS.unsure },
  confident: { ...GL_PRESETS.confident },
});

// Every preset keeps its own edited state, so switching IDLE -> UNSURE -> IDLE
// replays the transition between *your* versions of each, not the shipped ones.
function loadSaved(): SavedLab | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<SavedLab> & { theme?: FluidGLTheme; preset?: Preset };
    const slots = defaultSlots();

    if (parsed.slots) {
      for (const key of Object.keys(slots) as Preset[]) {
        if (parsed.slots[key]) slots[key] = { ...slots[key], ...parsed.slots[key] };
      }
    } else if (parsed.theme) {
      // older single-theme save: fold it into whichever preset was active
      const key = parsed.preset ?? "idle";
      slots[key] = { ...slots[key], ...parsed.theme };
    }

    return {
      slots,
      active: parsed.active ?? parsed.preset ?? "idle",
      duration: typeof parsed.duration === "number" ? parsed.duration : 1.6,
    };
  } catch {
    return null;
  }
}

export default function BackgroundLabGL() {
  const [initial] = useState(loadSaved);
  const [slots, setSlots] = useState<Slots>(initial?.slots ?? defaultSlots());
  const [preset, setPreset] = useState<Preset>(initial?.active ?? "idle");
  const [duration, setDuration] = useState(initial?.duration ?? 1.6);

  const theme = slots[preset];

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ slots, active: preset, duration }));
    } catch {
      /* private mode / quota: just skip persistence */
    }
  }, [slots, preset, duration]);

  const set = (key: keyof FluidGLTheme, value: string | number) => {
    setSlots((all) => ({ ...all, [preset]: { ...all[preset], [key]: value } }));
  };

  const resetSlot = () => {
    setSlots((all) => ({ ...all, [preset]: { ...GL_PRESETS[preset] } }));
  };

  return (
    <div className="relative min-h-screen">
      <FluidBackgroundGL theme={theme} duration={duration} />

      <aside className="fixed top-4 right-4 bottom-4 z-10 w-[340px] overflow-y-auto rounded-2xl border border-black/10 bg-white/75 p-4 font-mono text-[11px] text-slate-900 shadow-xl backdrop-blur-xl">
        <div className="mb-3 flex items-center justify-between">
          <span className="text-[10px] font-semibold tracking-[0.2em]">FLUID GL LAB</span>
          <span className="flex gap-1">
            <button
              onClick={resetSlot}
              className="rounded-md bg-slate-200 px-2 py-1 text-[10px] text-slate-700"
            >
              reset
            </button>
            <button
              onClick={() => void navigator.clipboard?.writeText(JSON.stringify(theme, null, 2))}
              className="rounded-md bg-slate-900 px-2 py-1 text-[10px] text-white"
            >
              copy JSON
            </button>
          </span>
        </div>

        <div className="mb-4 grid grid-cols-3 gap-1.5">
          {(Object.keys(GL_PRESETS) as Preset[]).map((p) => (
            <button
              key={p}
              onClick={() => setPreset(p)}
              className={`rounded-lg px-2 py-2 text-[10px] font-semibold uppercase tracking-wider ${
                preset === p ? "bg-slate-900 text-white" : "bg-slate-200/70 text-slate-700"
              }`}
            >
              {p}
            </button>
          ))}
        </div>

        <div className="mb-3 grid grid-cols-2 gap-1.5">
          {COLORS.map((k) => (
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

        {SLIDERS.map(({ key, min, max, step }) => (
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
      </aside>
    </div>
  );
}
