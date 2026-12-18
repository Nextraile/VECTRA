import { useEffect, useRef } from "react";

import { drawCircularWave } from "@/utils/visualizer/drawCircularWave";
import { waveConfig } from "@/config/wave.config";

import type { VisualizerProps } from "@/types/visualizer";

// Boost quiet speech so the ring visibly reacts to TTS and microphone input.
const AUDIO_GAIN = 1.5;

// Time constant for following the loudness of the live audio.
const ENVELOPE_MS = 90;

export function useCircularVisualizer({
  canvasRef,
  analyserRef,
  visualizerState,
}: VisualizerProps) {
  const stateRef = useRef(visualizerState);

  useEffect(() => {
    stateRef.current = visualizerState;
  }, [visualizerState]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const sampleCount = 256;
    const smoothedData = new Float32Array(sampleCount);

    let activeAnalyser: AnalyserNode | null = null;
    let data = new Uint8Array(0);

    let rotation = 0;
    let rafId = 0;
    let previousTime = 0;
    let audioLevel = 0;

    const draw = (time: number) => {
      rafId = requestAnimationFrame(draw);

      const deltaTime = previousTime
        ? Math.min(time - previousTime, 50)
        : 16;

      previousTime = time;

      const state = stateRef.current;
      const analyser = analyserRef.current;

      if (analyser !== activeAnalyser) {
        activeAnalyser = analyser;
        data = analyser ? new Uint8Array(analyser.fftSize) : new Uint8Array(0);
      }

      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      const dpr = window.devicePixelRatio || 1;

      if (!width || !height) return;

      if (
        canvas.width !== Math.round(width * dpr) ||
        canvas.height !== Math.round(height * dpr)
      ) {
        canvas.width = Math.round(width * dpr);
        canvas.height = Math.round(height * dpr);
      }

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const cx = width / 2;
      const cy = height / 2;

      // visualizer size
      const radius = Math.min(width, height) * 0.32;

      // height of the wave, don't change it.
      const amplitude = radius * 0.8;

      const smoothing = 1 - Math.exp(-deltaTime / 180);

      // rotation value
      rotation = (rotation + deltaTime * 0.0002) % (Math.PI * 2); // slow: 0.00006 average:0.0002

      // Read the live audio once per frame and follow its loudness. A raw
      // waveform changes every frame, so the ring is driven by the waveform
      // shape scaled by a smoothed loudness envelope.
      const audioDriven =
        state.status === "playing" && analyser !== null && data.length > 0;

      let framePeak = 0;

      if (audioDriven) {
        analyser.getByteTimeDomainData(data);

        let sumSquares = 0;
        let maxAbs = 0;

        for (let k = 0; k < data.length; k++) {
          const deviation = Math.abs(data[k] - 128);

          sumSquares += deviation * deviation;
          if (deviation > maxAbs) maxAbs = deviation;
        }

        const rms = Math.sqrt(sumSquares / data.length) / 128;
        const envelopeSmoothing = 1 - Math.exp(-deltaTime / ENVELOPE_MS);

        audioLevel += (rms - audioLevel) * envelopeSmoothing;
        framePeak = maxAbs / 128;
      } else {
        audioLevel = 0;
      }

      for (let i = 0; i < sampleCount; i++) {
        const angle = (i / sampleCount) * Math.PI * 2;
        let target = 0;

        if (state.status === "idle") {
          target =
            Math.sin(angle * 3 + rotation * 2) * 0.12 +
            Math.sin(angle * 5 - rotation) * 0.06;
        }

        if (state.status === "loading") {
          const pulse =
            Math.sin(time * 0.006) * 0.5 + 0.5;

          target =
            Math.sin(angle * 4 + time * 0.004) *
            (0.08 + pulse * 0.16) +
            Math.sin(angle * 7 - time * 0.003) * 0.04;
        }

        if (state.status === "playing") {
          if (audioDriven) {
            const index = Math.floor(
              (i / sampleCount) * data.length
            );

            let total = 0;
            const windowSize = 6;

            for (let j = -windowSize; j <= windowSize; j++) {
              const sampleIndex =
                (index + j + data.length) % data.length;

              total += data[sampleIndex];
            }

            const average = total / (windowSize * 2 + 1);

            // Normalise the waveform to its own peak so the shape survives
            // the per-frame smoothing, then scale by loudness.
            const shape = framePeak > 0.02
              ? ((average - 128) / 128) / framePeak
              : 0;

            const level = shape * audioLevel * AUDIO_GAIN;

            target = Math.max(-1, Math.min(1, level));
          } else if (state.simulated) {
            // simulated audio output for dev testing.
            const speech =
              Math.sin(time * 0.0013) * 0.4 +
              Math.sin(time * 0.0027) * 0.35 +
              Math.sin(time * 0.0041) * 0.25;

            const envelope = Math.pow(
              Math.max(0, speech),
              1.5
            );

            const detail =
              Math.sin(angle * 4 + time * 0.008) * 0.4 +
              Math.sin(angle * 9 - time * 0.011) * 0.3 +
              Math.sin(angle * 15 + time * 0.006) * 0.2 +
              Math.sin(angle * 22 - time * 0.014) * 0.1;

            const irregularity =
              Math.sin(angle * 31 + time * 0.019) * 0.025;

            target =
              detail * (0.035 + envelope * 0.3) +
              irregularity;
          }
        }

        // Real audio needs to move faster than the ambient states, otherwise
        // the per-frame waveform averages itself out.
        const step = audioDriven
          ? Math.max(smoothing, 0.35)
          : smoothing;

        smoothedData[i] += (target - smoothedData[i]) * step;
      }

      for (const config of waveConfig) {
        drawCircularWave({
          ctx,
          cx,
          cy,
          radius,
          amplitude,
          sampleCount,
          smoothedData,
          rotation,
          config,
        });
      }
    };

    rafId = requestAnimationFrame(draw)

    return () => {
      cancelAnimationFrame(rafId);
    };
  }, [canvasRef, analyserRef]);
}
