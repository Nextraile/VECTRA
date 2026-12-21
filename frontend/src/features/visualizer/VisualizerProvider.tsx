import {
  createContext,
  Dispatch,
  RefObject,
  SetStateAction,
  useCallback,
  useContext,
  useRef,
  useState,
} from "react";

import { useMicrophoneInput } from "@/hooks/useMicrophoneInput";
import type { VisualizerState } from "@/types/visualizer";

interface VisualizerContextValue {
  state: VisualizerState;
  setState: Dispatch<SetStateAction<VisualizerState>>;
  isListening: boolean;
  error: string | null;
  startListening: () => Promise<void>;
  stopListening: () => Promise<void>;
  toggleListening: () => void;
  analyserRef: RefObject<AnalyserNode | null>;
}

const VisualizerContext =
  createContext<VisualizerContextValue | null>(null);

export function useVisualizerContext() {
  const context = useContext(VisualizerContext);

  if (!context) {
    throw new Error(
      "useVisualizerContext must be used inside VisualizerProvider"
    );
  }

  return context;
}

export function VisualizerProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const analyserRef = useRef<AnalyserNode | null>(null);

  const [state, setState] = useState<VisualizerState>({
    status: "idle",
  });

  const handleMicStart = useCallback(() => {
    setState({
      status: "playing",
      source: "user",
    });
  }, []);

  const handleMicStop = useCallback(() => {
    // Only leave the listening state; never clobber a state that was
    // set after the mic stopped (e.g. simulated "speaking" from debug).
    setState((prev) =>
      prev.status === "playing" && prev.source === "user"
        ? { status: "idle" }
        : prev
    );
  }, []);

  const {
    error,
    isListening,
    startListening,
    stopListening,
    toggleListening,
  } = useMicrophoneInput({
    analyserRef,
    onStart: handleMicStart,
    onStop: handleMicStop,
  });

  const value: VisualizerContextValue = {
    state,
    setState,
    isListening,
    error,
    startListening,
    stopListening,
    toggleListening,
    analyserRef,
  };

  return (
    <VisualizerContext.Provider value={value}>
      {children}
    </VisualizerContext.Provider>
  );
}