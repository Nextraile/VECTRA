import { Mic, MicOff } from "lucide-react";
import type { AudioInputButtonProps } from "@/types/audio";

export default function AudioInputButton({
  isListening,
  onClick,
}: AudioInputButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={isListening ? "Stop Microphone" : "Start Microphone"}
      aria-pressed={isListening}
      className="audio-input-button"
    >
      {isListening ? <MicOff /> : <Mic />}
    </button>
  );
}