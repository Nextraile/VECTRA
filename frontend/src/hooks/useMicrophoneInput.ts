import { useCallback, useRef, useState } from "react";
import { MicrophoneInputProps } from "@/types/audio";

export function useMicrophoneInput({
  analyserRef,
  onStart,
  onStop,
}: MicrophoneInputProps) {
  const [isListening, setIsListening] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const contextRef = useRef<AudioContext | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);

  const startListening = useCallback(async () => {
    try {
      setError(null);

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });

      const ctx = new AudioContext();
      await ctx.resume();

      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.8;

      const source = ctx.createMediaStreamSource(stream);

      source.connect(analyser);

      contextRef.current = ctx;
      streamRef.current = stream;
      sourceRef.current = source;
      analyserRef.current = analyser;

      setIsListening(true);
      onStart();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to access microphone."
      );
    }
  }, [analyserRef, onStart]);

  const stopListening = useCallback(async () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());

    sourceRef.current?.disconnect();
    analyserRef.current = null;

    await contextRef.current?.close();

    streamRef.current = null;
    sourceRef.current = null;
    contextRef.current = null;

    setIsListening(false);
    onStop();
  }, [analyserRef, onStop]);

  const toggleListening = useCallback(async () => {
    if (isListening) {
      void stopListening();
    } else {
      void startListening();
    }
  }, [isListening, startListening, stopListening]);

  return {
    error,
    isListening,
    toggleListening,
    startListening,
    stopListening,
  }
}
