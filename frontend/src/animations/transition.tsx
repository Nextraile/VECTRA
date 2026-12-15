import { useRef } from "react";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";

import { ThemeTransitionProps } from "@/types/anim";

gsap.registerPlugin(useGSAP);

export function ThemeTransition({
  theme,
  origin,
  duration = 0.65,
  onComplete,
  onSwitch
}: ThemeTransitionProps) {
  const overlayRef = useRef<HTMLDivElement>(null);
  const previousThemeRef = useRef(theme);
  const onCompleteRef = useRef(onComplete);
  const onSwitchRef = useRef(onSwitch);

  // Keep the latest callback without restarting the animation.
  onCompleteRef.current = onComplete;
  onSwitchRef.current = onSwitch;

  useGSAP(
    () => {
      const overlay = overlayRef.current;

      if (!overlay) return;

      // Don't animate on initial render.
      if (previousThemeRef.current === theme) return;

      previousThemeRef.current = theme;

      const width = window.innerWidth;
      const height = window.innerHeight;

      const x = origin?.x ?? width / 2;
      const y = origin?.y ?? height / 2;

      // Calculate a radius large enough to cover the entire viewport.
      const radius = Math.hypot(
        Math.max(x, width - x),
        Math.max(y, height - y)
      );

      // Read the newly applied theme surface color.
      const surface =
        getComputedStyle(document.documentElement)
          .getPropertyValue("--on-surface")
          .trim() || (theme === "dark" ? "#000114" : "#FCFAFF");

      overlay.style.backgroundColor = surface;

      gsap.set(overlay, {
        display: "block",
        opacity: 1,
        clipPath: `circle(0px at ${x}px ${y}px)`,
      });

      const timeline = gsap.timeline({
        onComplete: () => {
          gsap.set(overlay, { display: "none" });
          onCompleteRef.current?.();
        },
      });

      timeline.to(overlay, {
        clipPath: `circle(${radius + 2}px at ${x}px ${y}px)`,
        duration: duration / 2,
        ease: "power3.in",
      });

      timeline.add(() => {
        onSwitchRef.current?.();
      });

      timeline.to(overlay, {
        opacity: 0,
        duration: duration / 2,
        ease: "power2.out",
      });
    },
    {
      dependencies: [theme, origin?.x, origin?.y, duration],
      scope: overlayRef,
      revertOnUpdate: true,
    }
  );

  return (
    <div
      ref={overlayRef}
      aria-hidden="true"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 99999, // LMAO
        display: "none",
        pointerEvents: "none",
        backgroundColor: "var(--surface)",
        clipPath: "circle(0px at 50% 50%)",
        willChange: "clip-path, opacity",
      }}
    />
  );
}
