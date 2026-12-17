import { Mic, MicOff } from "lucide-react";
import type { AudioInputButtonProps } from "@/types/audio";
import "@/styles/audio.css"

export default function AudioInputButton({
  isListening,
  onClick,
}: AudioInputButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={isListening ? "Stop microphone" : "Start microphone"}
      aria-pressed={isListening}
      className={`audio-button ${isListening ? "is-listening" : ""}`}
    >
      <span className="audio-button-fill" />

      <span className="audio-button-icon">
        {isListening ? <MicOff /> : <Mic />}
      </span>
    </button>
  );
}
