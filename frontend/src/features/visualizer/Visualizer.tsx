import { useRef } from "react";

import { useVisualizerContext } from "./VisualizerProvider";
import { useCircularVisualizer } from "@/hooks/useCircularVisualizer";

import VisualizerCanvas from "@/components/visualizer/VisualizerCanvas";
import AudioInputButton from "@/components/visualizer/AudioInputButton";

import { fadeUp } from "@/animations/entrance";
import "@/styles/visualizer.css"

export default function Visualizer() {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const {
    state,
    isListening,
    error,
    toggleListening,
    analyserRef,
  } = useVisualizerContext();

  useCircularVisualizer({
    canvasRef,
    analyserRef,
    visualizerState: state,
  });

  fadeUp(containerRef);

  return (
    <main
      ref={containerRef}
      className="flex min-h-screen flex-col items-center justify-center"
    >
      <VisualizerCanvas
        canvasRef={canvasRef}
        state={state}
      />

      <AudioInputButton
        isListening={isListening}
        onClick={toggleListening}
      />

      {error && <p role="alert">{error}</p>}
    </main>
  );
}