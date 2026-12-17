import { useRef } from "react";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";
import { ScrambleTextPlugin } from "gsap/ScrambleTextPlugin";

gsap.registerPlugin(useGSAP, ScrambleTextPlugin);

interface ResponseOverlayProps {
  text: string;
}

export default function ResponseOverlay({
  text,
}: ResponseOverlayProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLParagraphElement>(null);

  useGSAP(() => {
    if (!text || !textRef.current) return;

    gsap.fromTo(
      containerRef.current,
      { opacity: 0, y: 10 },
      { opacity: 1, y: 0, duration: 0.4, ease: "power2.out" }
    );

    gsap.to(textRef.current, {
      scrambleText: {
        text,
        chars: "ﾊﾐﾋｰｳｼﾅﾓﾆｻ012345789",
        speed: 0.3,
      },
      duration: 2.5,
      ease: "none",
    });
  }, {
    scope: containerRef,
    dependencies: [text],
    revertOnUpdate: true,
  });

  if (!text) return null;

  return (
    <div ref={containerRef} className="response-overlay">
      <span className="response-label">
        RESPONSE
      </span>

      <p ref={textRef} className="response-text">
        {text}
      </p>
    </div>
  );
}
