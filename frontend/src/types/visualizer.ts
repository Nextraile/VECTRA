import { RefObject } from "react";

export type VisualizerState =
  | { status: "idle"; label?: string }
  | { status: "loading"; label?: string }
  | {
    status: "playing";
    source: "user" | "model";
    simulated?: boolean;
    label?: string;
  };

export interface VisualizerProps {
  canvasRef: RefObject<HTMLCanvasElement | null>;
  analyserRef: RefObject<AnalyserNode | null>;
  visualizerState: VisualizerState
}

export interface VisualizerCanvasProps {
  canvasRef: RefObject<HTMLCanvasElement | null>;
  state: VisualizerState
}

export interface WaveProps {
  offset: number;
  scale: number;
  opacity: number;
  lineWidth: number;
}

export interface DrawWaveProps {
  ctx: CanvasRenderingContext2D;
  cx: number;
  cy: number;
  radius: number;
  amplitude: number;
  sampleCount: number;
  smoothedData: Float32Array;
  rotation: number;
  config: WaveProps;
}
