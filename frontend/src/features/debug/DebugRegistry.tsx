import type { DebugModule } from "@/types/debug";

export const debugModules: DebugModule[] = [
  {
    id: "visualizer",
    label: "Visualizer",
    description: "Test audio visualization states."
  },
  {
    id: "phase",
    label: "Phase",
    description: "Switch page phases and replay the transition."
  },
  {
    id: "theme",
    label: "Theme",
    description: "Test theme color."
  }
]