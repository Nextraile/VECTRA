import { useState } from "react";

import type { VisualizerDebugProps } from "@/types/debug";
import { visualizerStates } from "@/config/visualizer.config";

export default function VisualizerDebug({
  state,
  onStateChange,
  isListening,
  startListening,
  stopListening,
}: VisualizerDebugProps) {
  const [simulateAudio, setSimulateAudio] = useState(true);

  const states = visualizerStates.map(({ label, value }) => ({
    label,
    value:
      value.status === "playing" && value.source === "model"
        ? { ...value, simulated: simulateAudio }
        : value,
  }));

  const activeLabel =
    state.status === "playing" && state.source === "user"
      ? "Listening"
      : state.status === "playing" && state.source === "model"
        ? "Speaking"
        : state.status === "loading"
          ? "Loading"
          : "Idle";

  return (
    <section className="visualizer-debug">
      <span className="debug-panel-label">
        VISUALIZER STATE
      </span>

      <div className="debug-panel-states">
        {states.map(({ label, value }) => (
          <button
            key={label}
            type="button"
            className={activeLabel === label ? "active" : ""}
            onClick={() => {
              if (label === "Listening") {
                if (isListening) {
                  void stopListening();
                } else {
                  void startListening();
                }
                return;
              }

              if (isListening) {
                void stopListening();
              }

              onStateChange(value);
            }}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="debug-panel-section">
        <label className="debug-panel-option">
          <span>
            <strong>Simulated output</strong>
            <small>Generate fake audio output</small>
          </span>

          <input
            type="checkbox"
            checked={simulateAudio}
            onChange={(event) => {
              const enabled = event.target.checked;
              setSimulateAudio(enabled);

              if (
                state.status === "playing" &&
                state.source === "model"
              ) {
                onStateChange({
                  ...state,
                  simulated: enabled,
                });
              }
            }}
          />
        </label>
      </div>
    </section>
  );
}
