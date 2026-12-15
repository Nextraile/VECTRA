import { useRef } from "react";

import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";

import "@/styles/pixel-reveal.css";

import type { PixelRevealProps } from "@/types/anim";

gsap.registerPlugin(useGSAP);

export function PixelReveal({
  children,
  origin = "bottom-left",
  pixelSize = 16,
  duration = 0.5,
  stagger = 0.015,
  isVisible,
  onExitComplete,
}: PixelRevealProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const timelineRef = useRef<gsap.core.Timeline | null>(null);

  useGSAP(
    () => {
      const container = containerRef.current;
      const overlay = overlayRef.current;

      if (!container || !overlay) return;

      const columns = Math.ceil(
        container.offsetWidth / pixelSize
      );

      const rows = Math.ceil(
        container.offsetHeight / pixelSize
      );

      const pixels: HTMLDivElement[] = [];
      const fragment = document.createDocumentFragment();

      for (let y = 0; y < rows; y++) {
        for (let x = 0; x < columns; x++) {
          const pixel = document.createElement("div");

          pixel.className = "pixel-reveal-pixel";

          fragment.appendChild(pixel);
          pixels.push(pixel);
        }
      }

      overlay.replaceChildren(fragment);

      overlay.style.gridTemplateColumns = `repeat(${columns}, 1fr)`;
      overlay.style.gridTemplateRows = `repeat(${rows}, 1fr)`;

      const targetX = origin.includes("right") ? columns - 1 : 0;
      const targetY = origin.includes("bottom") ? rows - 1 : 0;

      const sortedPixels = pixels
        .map((pixel, index) => {
          const x = index % columns;
          const y = Math.floor(index / columns);

          const distance =
            Math.abs(x - targetX) +
            Math.abs(y - targetY);

          return { pixel, distance };
        })
        .sort((a, b) => a.distance - b.distance)
        .map(({ pixel }) => pixel);

      const timeline = gsap.timeline({
        onComplete: () => {
          if (!isVisible) {
            onExitComplete?.();
          }
        },
      });

      timelineRef.current = timeline;

      if (isVisible) {
        // Reveal content.
        gsap.set(overlay, { display: "grid" });
        gsap.set(pixels, { opacity: 1 });

        timeline.to(sortedPixels, {
          opacity: 0,
          duration,
          stagger,
          ease: "power2.out",
        });

        timeline.set(overlay, {
          display: "none",
        });
      } else {
        // Hide content.
        gsap.set(overlay, { display: "grid" });
        gsap.set(pixels, { opacity: 0 });

        timeline.to(sortedPixels, {
          opacity: 1,
          duration,
          stagger,
          ease: "power2.out",
        });
      }
    },
    {
      scope: containerRef,
      dependencies: [
        isVisible,
        origin,
        pixelSize,
        duration,
        stagger,
      ],
      revertOnUpdate: true,
    }
  );

  return (
    <div
      ref={containerRef}
      className="pixel-reveal"
      style={{
        visibility: isVisible ? "visible" : "visible",
      }}
    >
      {children}

      <div
        ref={overlayRef}
        className="pixel-reveal-overlay"
      />
    </div>
  );
}
