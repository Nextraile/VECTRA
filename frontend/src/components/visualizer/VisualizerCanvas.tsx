import { VisualizerCanvasProps } from "@/types/visualizer";

import { visualizerStatus } from "@/config/visualizer.config";

export default function VisualizerCanvas({
  canvasRef,
  state,
}: VisualizerCanvasProps) {
  const statusText = visualizerStatus(state)

  return (
    <div className="relative aspect-square w-[min(90vw,700px)]">
      <canvas
        ref={canvasRef}
        className="absolute inset-0 h-full w-full"
      />

      <div className="absolute inset-0 flex items-center justify-center">
        <div className="text-center">

          <h1 className="mt-3 text-xl font-medium">
            {statusText}
          </h1>
        </div>
      </div>
    </div>
  );
}
