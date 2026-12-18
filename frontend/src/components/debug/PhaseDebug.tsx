import { useState } from "react";

import {
  emitDebugPhase,
  type DebugPagePhase,
} from "@/features/debug/debugPhase";

const phases: { label: string; value: DebugPagePhase }[] = [
  { label: "Input", value: "input" },
  { label: "Thinking", value: "loading" },
  { label: "Response", value: "response" },
];

export default function PhaseDebug() {
  const [phase, setPhase] = useState<DebugPagePhase>("input");

  return (
    <section className="phase-debug">
      <span className="debug-panel-label">PAGE PHASE</span>

      <div className="debug-panel-states">
        {phases.map(({ label, value }) => (
          <button
            key={value}
            type="button"
            className={phase === value ? "active" : ""}
            onClick={() => {
              setPhase(value);
              emitDebugPhase(value);
            }}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="debug-panel-section">
        <label className="debug-panel-option">
          <span>
            <strong>Phase preview</strong>
            <small>Replays the page transition animation.</small>
          </span>
        </label>
      </div>
    </section>
  );
}
