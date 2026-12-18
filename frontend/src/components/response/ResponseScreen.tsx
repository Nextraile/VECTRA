import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";

import Visualizer from "@/features/visualizer/Visualizer";
import ResponseOverlay from "@/components/response/ResponseOverlay";
import ReferenceModal from "@/components/response/ReferenceModal";
import { useVisualizerContext } from "@/features/visualizer/VisualizerProvider";
import type { Reference } from "@/types/api";
import { contentVariants } from "@/animations/panel";

gsap.registerPlugin(useGSAP);

interface ResponseScreenProps {
  thinking?: boolean;
  response: string;
  references?: Reference[];
  audioBase64?: string;
  onTryAgain: () => void;
  onFinish: () => void;
}

export default function ResponseScreen({
  thinking = false,
  response,
  references = [],
  audioBase64 = "",
  onTryAgain,
  onFinish,
}: ResponseScreenProps) {
  const { setState, analyserRef } = useVisualizerContext();

  const [referencesOpen, setReferencesOpen] = useState(false);

  // Play the synthesized answer and feed it to the circular visualizer.
  useEffect(() => {
    if (thinking) return;

    if (!audioBase64) {
      setState({ status: "idle" });
      return;
    }

    let cancelled = false;
    let context: AudioContext | null = null;
    let source: AudioBufferSourceNode | null = null;
    let analyser: AnalyserNode | null = null;

    const startPlayback = async () => {
      try {
        const bytes = Uint8Array.from(atob(audioBase64), (char) =>
          char.charCodeAt(0)
        );

        context = new AudioContext();

        const buffer = await context.decodeAudioData(bytes.buffer);

        if (cancelled) {
          void context.close().catch(() => undefined);
          return;
        }

        analyser = context.createAnalyser();

        analyser.fftSize = 1024;
        analyser.smoothingTimeConstant = 0.8;

        source = context.createBufferSource();
        source.buffer = buffer;
        source.connect(analyser);
        analyser.connect(context.destination);

        source.onended = () => {
          if (!cancelled) setState({ status: "idle" });
        };

        analyserRef.current = analyser;

        await context.resume();

        if (cancelled) return;

        setState({ status: "playing", source: "model" });
        source.start();
      } catch (error) {
        console.error("Answer audio playback failed:", error);

        if (!cancelled) setState({ status: "idle" });
      }
    };

    void startPlayback();

    return () => {
      cancelled = true;

      try {
        source?.stop();
      } catch {
        // already stopped
      }

      source?.disconnect();

      if (analyserRef.current === analyser) analyserRef.current = null;

      void context?.close().catch(() => undefined);
    };
  }, [thinking, audioBase64, analyserRef, setState]);

  return (
    <main className="response-screen">
      <div className="response-screen__content">
        <motion.div
          layoutId="visualizer"
          className="response-screen__visualizer"
          transition={{ type: "spring", stiffness: 180, damping: 26, mass: 0.8 }}
        >
          <Visualizer />
        </motion.div>

        <motion.div
          className="response-screen__response"
          variants={contentVariants}
        >
          {!thinking && references.length > 0 && (
            <div className="response-references">
              <p className="response-references__summary">
                Answer based on{" "}
                <button
                  type="button"
                  className="response-references__toggle"
                  aria-expanded={referencesOpen}
                  onClick={() => setReferencesOpen((open) => !open)}
                >
                  {references.length} data
                </button>
              </p>
            </div>
          )}

          <ResponseOverlay
            text={thinking ? "...." : response}
            pending={thinking}
          />


          {!thinking && (
            <div className="response-screen__actions">
              <button
                type="button"
                onClick={onTryAgain}
                className="response-screen__button"
              >
                Try again
              </button>

              <button
                type="button"
                onClick={onFinish}
                className="response-screen__button response-screen__button--primary"
              >
                Finish
              </button>
            </div>
          )}
        </motion.div>
      </div>

      {!thinking && referencesOpen && (
        <ReferenceModal
          references={references}
          onClose={() => setReferencesOpen(false)}
        />
      )}
    </main>
  );
}
