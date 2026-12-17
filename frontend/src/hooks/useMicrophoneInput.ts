import { useCallback, useEffect, useRef, useState } from "react";
import type { MicrophoneInputProps } from "@/types/audio";

type Lifecycle = "idle" | "starting" | "active" | "stopping";

function stopTracks(stream: MediaStream | null) {
  stream?.getTracks().forEach((track) => track.stop());
}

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

  // Guards against double-start and stop/start races: every operation
  const lifecycleRef = useRef<Lifecycle>("idle");
  const sessionRef = useRef(0);
  const startPromiseRef = useRef<Promise<void> | null>(null);
  const stopPromiseRef = useRef<Promise<void> | null>(null);

  const startListening = useCallback((): Promise<void> => {
    if (lifecycleRef.current === "active") return Promise.resolve();
    if (lifecycleRef.current === "starting" && startPromiseRef.current) {
      return startPromiseRef.current;
    }

    const session = ++sessionRef.current;
    lifecycleRef.current = "starting";
    const isStale = () => sessionRef.current !== session;

    const promise = (async () => {
      let stream: MediaStream | null = null;
      let context: AudioContext | null = null;
      let source: MediaStreamAudioSourceNode | null = null;
      let analyser: AnalyserNode | null = null;

      try {
        setError(null);

        stream = await navigator.mediaDevices.getUserMedia({
          audio: true,
        });
        if (isStale()) {
          stopTracks(stream);
          return;
        }

        context = new AudioContext();
        await context.resume();
        if (isStale()) {
          stopTracks(stream);
          await context.close().catch(() => undefined);
          return;
        }

        analyser = context.createAnalyser();
        analyser.fftSize = 1024;
        analyser.smoothingTimeConstant = 0.8;

        source = context.createMediaStreamSource(stream);
        source.connect(analyser);

        if (isStale()) {
          source.disconnect();
          stopTracks(stream);
          await context.close().catch(() => undefined);
          return;
        }

        contextRef.current = context;
        streamRef.current = stream;
        sourceRef.current = source;
        analyserRef.current = analyser;

        lifecycleRef.current = "active";
        setIsListening(true);
        onStart();
      } catch (err) {
        source?.disconnect();
        stopTracks(stream);
        await context?.close().catch(() => undefined);

        if (contextRef.current === context) contextRef.current = null;
        if (streamRef.current === stream) streamRef.current = null;
        if (sourceRef.current === source) sourceRef.current = null;
        if (analyserRef.current === analyser) analyserRef.current = null;

        if (!isStale()) {
          lifecycleRef.current = "idle";
          setIsListening(false);
          setError(
            err instanceof Error ? err.message : "Unable to access microphone."
          );
        }
      }
    })();

    startPromiseRef.current = promise;
    const clearStartPromise = () => {
      if (startPromiseRef.current === promise) startPromiseRef.current = null;
    };
    void promise.then(clearStartPromise, clearStartPromise);

    return promise;
  }, [analyserRef, onStart]);

  const stopListening = useCallback((): Promise<void> => {
    if (lifecycleRef.current === "stopping" && stopPromiseRef.current) {
      return stopPromiseRef.current;
    }

    const promise = (async () => {
      const wasActive = lifecycleRef.current === "active";
      const wasStarting = lifecycleRef.current === "starting";

      const session = ++sessionRef.current;

      const stream = streamRef.current;
      const source = sourceRef.current;
      const context = contextRef.current;
      const inFlightStart = startPromiseRef.current;

      streamRef.current = null;
      sourceRef.current = null;
      contextRef.current = null;
      analyserRef.current = null;

      if (!wasActive && !wasStarting && !stream && !context) {
        lifecycleRef.current = "idle";
        return;
      }

      lifecycleRef.current = "stopping";

      source?.disconnect();
      stopTracks(stream);

      if (inFlightStart) await inFlightStart.catch(() => undefined);

      await context?.close().catch(() => undefined);

      if (sessionRef.current !== session) return;

      lifecycleRef.current = "idle";
      setIsListening(false);
      if (wasActive) onStop();
    })();

    stopPromiseRef.current = promise;
    const clearStopPromise = () => {
      if (stopPromiseRef.current === promise) stopPromiseRef.current = null;
    };
    void promise.then(clearStopPromise, clearStopPromise);

    return promise;
  }, [analyserRef, onStop]);

  const toggleListening = useCallback(() => {
    if (
      lifecycleRef.current === "active" ||
      lifecycleRef.current === "starting"
    ) {
      void stopListening();
    } else {
      void startListening();
    }
  }, [startListening, stopListening]);

  // Release the mic and audio resources on unmount. No setState/onStop:
  // the owner is unmounting too.
  useEffect(() => {
    return () => {
      sessionRef.current++;
      lifecycleRef.current = "idle";

      const context = contextRef.current;
      stopTracks(streamRef.current);
      sourceRef.current?.disconnect();
      analyserRef.current = null;

      streamRef.current = null;
      sourceRef.current = null;
      contextRef.current = null;
      startPromiseRef.current = null;
      stopPromiseRef.current = null;

      void context?.close().catch(() => undefined);
    };
  }, [analyserRef]);

  return {
    error,
    isListening,
    toggleListening,
    startListening,
    stopListening,
  };
}
