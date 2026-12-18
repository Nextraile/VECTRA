import { useState } from "react";
import { Code, X } from "lucide-react";

import { debugModules } from "./DebugRegistry";
import { PixelReveal } from "@/animations/reveal";
import { useVisualizerContext } from "@/features/visualizer/VisualizerProvider";
import VisualizerDebug from "@/components/debug/VisualizerDebug";
import ThemeDebug from "@/components/debug/ThemeDebug";
import PhaseDebug from "@/components/debug/PhaseDebug";
import "@/styles/debug-panel.css";

export function DebugPanel() {
  const [isOpen, setIsOpen] = useState(false);
  const [shouldRender, setShouldRender] = useState(false);
  const [activeModule, setActiveModule] = useState("visualizer");

  const {
    state,
    setState,
    isListening,
    startListening,
    stopListening,
  } = useVisualizerContext();

  const selectedModule = debugModules.find(
    (module) => module.id === activeModule
  );

  return (
    <div className="debug-tools">
      {shouldRender && (
        <PixelReveal
          isVisible={isOpen}
          origin="bottom-left"
          pixelSize={24}
          duration={0.8}
          stagger={0.002}
          onExitComplete={() => setShouldRender(false)}
        >
          <section className="debug-panel">
            <header className="debug-panel-header">
              <div>
                <span className="debug-panel-eyebrow">
                  DEVELOPER TOOLS
                </span>
                <h3>{selectedModule?.label ?? "Debug Panel"}</h3>
              </div>

              <button
                type="button"
                onClick={() => setIsOpen(false)}
                aria-label="Close debug panel"
              >
                <X size={18} />
              </button>
            </header>

            <div className="debug-panel-body">
              <nav className="debug-panel-navigation">
                {debugModules.map((module) => (
                  <button
                    key={module.id}
                    type="button"
                    className={
                      activeModule === module.id ? "active" : ""
                    }
                    onClick={() => setActiveModule(module.id)}
                  >
                    {module.label}
                  </button>
                ))}
              </nav>

              <div className="debug-panel-content">
                {selectedModule?.id === "visualizer" && (
                  <VisualizerDebug
                    state={state}
                    onStateChange={setState}
                    isListening={isListening}
                    startListening={startListening}
                    stopListening={stopListening}
                  />
                )}

                {selectedModule?.id === "phase" && (
                  <PhaseDebug />
                )}

                {selectedModule?.id === "theme" && (
                  <ThemeDebug />
                )}
              </div>
            </div>

            <footer className="debug-panel-footer">
              <span>Active module</span>
              <strong>{selectedModule?.label ?? "None"}</strong>
            </footer>
          </section>
        </PixelReveal>
      )}

      <button
        type="button"
        className="debug-tools-trigger"
        onClick={() => {
          if (!isOpen) {
            setShouldRender(true);
            setIsOpen(true);
          } else {
            setIsOpen(false);
          }
        }}
      >
        {isOpen ? <X size={20} /> : <Code size={20} />}
      </button>
    </div>
  );
}
