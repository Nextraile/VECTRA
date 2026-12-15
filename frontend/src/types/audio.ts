import { RefObject } from "react";

export type MicrophoneInputProps = {
  analyserRef: RefObject<AnalyserNode | null>;
  onStart: () => void;
  onStop: () => void;
};

export type AudioInputButtonProps = {
  isListening: boolean;
  onClick: () => void;
};