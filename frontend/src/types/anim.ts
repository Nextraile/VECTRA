import { ReactNode } from "react";

export type Origin = | "top-left" | "top-right" | "bottom-left" | "bottom-right";

export interface PixelRevealProps {
  children: ReactNode;
  origin?: Origin;
  pixelSize?: number;
  duration?: number;
  stagger?: number;
  isVisible: boolean;
  onExitComplete?: () => void;
}

export interface ThemeTransitionProps {
  theme: "light" | "dark";
  origin?: {
    x: number;
    y: number;
  };
  duration?: number;
  onComplete?: () => void;
  onSwitch?: () => void;
}