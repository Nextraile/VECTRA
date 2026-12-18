import type { DebugPagePhase } from "@/types/debug";

export type { DebugPagePhase };

const PHASE_EVENT = "vectra:debug-phase";

export function emitDebugPhase(phase: DebugPagePhase) {
  window.dispatchEvent(
    new CustomEvent<DebugPagePhase>(PHASE_EVENT, { detail: phase })
  );
}

export function onDebugPhase(handler: (phase: DebugPagePhase) => void) {
  const listener = (event: Event) => {
    handler((event as CustomEvent<DebugPagePhase>).detail);
  };

  window.addEventListener(PHASE_EVENT, listener);

  return () => window.removeEventListener(PHASE_EVENT, listener);
}
