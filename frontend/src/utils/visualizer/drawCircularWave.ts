// import type { DO_NOT_USE_OR_YOU_WILL_BE_FIRED_CALLBACK_REF_RETURN_VALUES } from "react";
// LMAO

import type { DrawWaveProps } from "@/types/visualizer";

export function drawCircularWave({
  ctx,
  cx, cy,
  radius,
  amplitude,
  sampleCount,
  smoothedData,
  rotation,
  config,
}: DrawWaveProps) {
  ctx.beginPath();

  for (let i = 0; i <= sampleCount; i++) {
    const index = i % sampleCount;

    const angle =
      (index / sampleCount) * Math.PI * 2 +
      rotation +
      config.offset;

    // use the same waveform with a different scale.
    const secondary = config.offset !== 0;

    const sample = secondary ? smoothedData[(index + 12) % sampleCount] * 0.7 : smoothedData[index];
    const r = radius * config.scale + sample * amplitude * config.scale;

    const x = cx + Math.cos(angle) * r;
    const y = cy + Math.sin(angle) * r;

    if (i === 0) {
      ctx.moveTo(x, y);
    } else {
      ctx.lineTo(x, y);
    }
  }

  const color = getComputedStyle(document.documentElement)
    .getPropertyValue("--on-surface")
    .trim();

  ctx.strokeStyle = color;
  ctx.globalAlpha = config.opacity;
  ctx.lineWidth = config.lineWidth;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.stroke();
}
