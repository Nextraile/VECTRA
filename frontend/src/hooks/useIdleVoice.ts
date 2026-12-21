import { useCallback, useEffect, useRef } from "react";

import { useVisualizerContext } from "@/features/visualizer/VisualizerProvider";

/**
 * Bundled idle prompts. The glob keeps the list in sync with the folder, and
 * `?url` gives Vite-managed asset URLs that survive the production build.
 */
const voiceUrls = Object.values(
  import.meta.glob("../assets/voices/*.mp3", {
    eager: true,
    query: "?url",
    import: "default",
  })
) as string[];

// Matches the idle heading so only the ring reacts while a prompt plays.
const IDLE_LABEL = "AI Assistant";

/**
 * Plays a random idle prompt and routes it through an AnalyserNode, so the
 * circular visualizer reacts to the voice instead of its idle animation.
 */
export function useIdleVoice() {
  const { analyserRef, setState } = useVisualizerContext();

  const contextRef = useRef<AudioContext | null>(null);
  const buffersRef = useRef<Map<string, AudioBuffer>>(new Map());
  const activeRef = useRef<{
    source: AudioBufferSourceNode;
    analyser: AnalyserNode;
  } | null>(null);
  const requestRef = useRef(0);

  const stopActive = useCallback(() => {
    const active = activeRef.current;

    if (!active) return;

    activeRef.current = null;
    active.source.onended = null;

    try {
      active.source.stop();
    } catch {
      // Already stopped or never started.
    }

    active.source.disconnect();
    active.analyser.disconnect();

    if (analyserRef.current === active.analyser) analyserRef.current = null;
  }, [analyserRef]);

  const play = useCallback(async () => {
    if (voiceUrls.length === 0) return;

    // Guards against an older clip starting after a newer detection.
    const request = ++requestRef.current;

    try {
      let context = contextRef.current;

      if (!context) {
        context = new AudioContext();
        contextRef.current = context;
      }

      const url = voiceUrls[Math.floor(Math.random() * voiceUrls.length)];

      let buffer = buffersRef.current.get(url);

      if (!buffer) {
        const response = await fetch(url);
        buffer = await context.decodeAudioData(await response.arrayBuffer());
        buffersRef.current.set(url, buffer);
      }

      if (requestRef.current !== request) return;

      await context.resume();

      // Browsers block audio until the page has received a user gesture.
      if (context.state !== "running") {
        console.warn("Idle voice blocked by the browser autoplay policy.");
        return;
      }

      stopActive();

      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.8;

      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(analyser);
      analyser.connect(context.destination);

      const active = { source, analyser };
      activeRef.current = active;

      // The visualizer reads this analyser and switches to its audio-driven
      // mode while the state is "playing".
      analyserRef.current = analyser;
      setState({ status: "playing", source: "model", label: IDLE_LABEL });

      source.onended = () => {
        if (activeRef.current !== active) return;

        activeRef.current = null;
        source.disconnect();
        analyser.disconnect();

        if (analyserRef.current === analyser) analyserRef.current = null;

        setState((prev) =>
          prev.status === "playing" && prev.source === "model"
            ? { status: "idle" }
            : prev
        );
      };

      source.start();
    } catch (error) {
      console.error("Idle voice playback failed:", error);
    }
  }, [analyserRef, setState, stopActive]);

  // Release the audio context when the owner unmounts.
  useEffect(() => {
    return () => {
      stopActive();

      const context = contextRef.current;
      contextRef.current = null;
      void context?.close().catch(() => undefined);
    };
  }, [stopActive]);

  return play;
}
