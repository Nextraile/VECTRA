import type { VisualizerState } from "@/types/visualizer";

export const visualizerStatus = (state: VisualizerState): string => {
  switch (state.status) {
    case "idle":
      return state.label ?? "AI Assistant";

    case "loading":
      return state.label ?? "Thinking...";

    case "playing":
      return state.label
        ?? (state.source === "user" ? "Listening..." : "Speaking...");
  }
};

export const visualizerStates: {
  label: string;
  value: VisualizerState;
}[] = [
  {
    label: "Idle",
    value: { status: "idle" },
  },
  {
    label: "Listening",
    value: {
      status: "playing",
      source: "user",
    },
  },
  {
    label: "Loading",
    value: { status: "loading" },
  },
  {
    label: "Speaking",
    value: {
      status: "playing",
      source: "model",
    },
  },
];