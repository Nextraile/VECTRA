import type { VisualizerState } from "./visualizer";

export type Theme = "light" | "dark";

export interface VisualizerDebugProps {
  state: VisualizerState;
  onStateChange: (state: VisualizerState) => void;

  isListening: boolean;
  startListening: () => Promise<void>;
  stopListening: () => Promise<void>;
}

export interface ThemeDebugProps {
  theme: Theme;
  onThemeChange: (theme: Theme) => void;
}

export interface DebugContext {
  visualizer: VisualizerDebugProps;
  theme: ThemeDebugProps;
}

export interface DebugPanelProps {
  visualizer: VisualizerDebugProps;
  theme: ThemeDebugProps;
}

export interface DebugModule {
  id: keyof DebugContext;
  label: string;
  description?: string;
}