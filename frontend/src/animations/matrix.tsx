import { useRef } from "react";
import { useGSAP } from "@gsap/react";
import { gsap } from "gsap";

import "@/styles/matrix-rain.css";

interface MatrixRainProps {
  columns?: number;
  className?: string;
}

const CHARS = "ﾊﾐﾋｰｳｼﾅﾓﾆｻ012345789";

function randomChar() {
  return CHARS[Math.floor(Math.random() * CHARS.length)];
}

export default function MatrixRain({
  columns = 35,
  className = "",
}: MatrixRainProps) {
  const containerRef = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      const container = containerRef.current;
      if (!container) return;

      container.innerHTML = "";
      const containerHeight = container.offsetHeight;

      const streams: HTMLDivElement[] = [];

      for (let i = 0; i < columns; i++) {
        const stream = document.createElement("div");

        stream.className = "matrix-rain__stream";

        const length = gsap.utils.random(8, 20, 1);

        for (let j = 0; j < length; j++) {
          const char = document.createElement("span");

          char.textContent = randomChar();
          stream.appendChild(char);
        }

        stream.style.left = `${(i / columns) * 100}%`;

        container.appendChild(stream);
        streams.push(stream);
      }

      streams.forEach((stream) => {
        const chars = Array.from(stream.children);
      
        const containerHeight = container.offsetHeight;
      
        gsap.fromTo(
          stream,
          {
            y: -stream.offsetHeight,
            opacity: gsap.utils.random(0.15, 0.5),
          },
          {
            y: containerHeight,
            duration: gsap.utils.random(5, 12),
            repeat: -1,
            ease: "none",
            delay: gsap.utils.random(0, 10),
          }
        );
      
        chars.forEach((char) => {
          gsap.to(char, {
            opacity: gsap.utils.random(0.2, 1),
            duration: gsap.utils.random(0.2, 0.8),
            repeat: -1,
            yoyo: true,
            ease: "sine.inOut",
          });
      
          const changeChar = () => {
            char.textContent = randomChar();
      
            gsap.delayedCall(
              gsap.utils.random(0.08, 0.4),
              changeChar
            );
          };
      
          gsap.delayedCall(
            gsap.utils.random(0, 2),
            changeChar
          );
        });
      });
    },
    {
      scope: containerRef,
    }
  );

  return (
    <div
      ref={containerRef}
      className={`matrix-rain ${className}`}
      aria-hidden="true"
    />
  );
}
