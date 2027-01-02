import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import Visualizer from "@/features/visualizer/Visualizer";
import { useVisualizerContext } from "@/features/visualizer/VisualizerProvider";
import Layout from "@/layouts/Layout";
import AudioInputExperience, {
  AudioInputExperienceHandle,
  AudioExperiencePhase,
} from "@/components/audio/AudioInputExperience";
import ResponseScreen from "@/components/response/ResponseScreen";
import { getAnswer, transcribeAudio } from "@/network/api";
import { useRangeSocket } from "@/hooks/useRangeSocket";
import { useIdleVoice } from "@/hooks/useIdleVoice";
import { RANGE_SOCKET_URL } from "@/config/env";
import { onDebugPhase } from "@/features/debug/debugPhase";
import { contentVariants, panelVariants } from "@/animations/panel";
import { FluidBackgroundGL, GL_PRESETS } from "@/components/background/FluidBackgroundGL";
import type { Confidence } from "@/types/api";
import type { Reference } from "@/types/api";

type PagePhase = "input" | "loading" | "response";

const DEBUG_ANSWER =
  "The podcast room is on the first floor of the library.";

const DEBUG_REFERENCES: Reference[] = [
  {
    question: "Di mana ruang podcast?",
    answer: "Ruang podcast berada di Lantai 1.",
    source: "qa.csv",
    image: null,
    link: [],
  },
  {
    question: "Jam buka perpustakaan?",
    answer: "Buka 08.00-16.00.",
    source: "qa.csv",
    image: null,
    link: [],
  },
];

export default function Main() {
  // const response = "I found several books about artificial intelligence in our library collection.";
  const [pagePhase, setPagePhase] = useState<PagePhase>("input");
  const [response, setResponse] = useState("");
  const [references, setReferences] = useState<Reference[]>([]);
  const [answerAudio, setAnswerAudio] = useState("");
  const [confidence, setConfidence] = useState<Confidence | null>(null);
  const [experienceKey, setExperienceKey] = useState(0);

  const { setState } = useVisualizerContext();

  const shouldListenRef = useRef(false);

  const audioExperienceRef = useRef<AudioInputExperienceHandle>(null);

  // Latest input phase, so the sensor callback can check "idle" without
  // re-subscribing or re-rendering.
  const inputPhaseRef = useRef<AudioExperiencePhase>("idle");

  const playIdleVoice = useIdleVoice();

  // // Called when transcription is complete.
  // const handleTranscription = async (audio: Blob) => {
  //   // Replace with your backend transcription request.
  //   // Expected result: transcribed text.
  //   return "Can you help me find books about artificial intelligence?";
  // };

  const handleTranscribe = async (audio: Blob): Promise<string> => {
    // The backend validates the upload by extension, so name the file
    // after the recorder's actual mime type.
    const extension = audio.type.includes("ogg")
      ? "ogg"
      : audio.type.includes("mp4")
        ? "m4a"
        : "webm";

    const result = await transcribeAudio(audio, `audio.${extension}`);

    if (!result.text.trim()) {
      throw new Error("No speech was detected in the recording.");
    }

    return result.text;
  };

  // // Called when the user submits the reviewed transcript.
  // const handleSend = async (query: string) => {
  //   setResponse("");

  //   setState({ status: "loading" });

  //   try {
  //     // Replace with your model backend request.
  //     const result = {
  //       text: "I found several books about artificial intelligence in our library collection."
  //     };

  //     setResponse(result.text);

  //     setState({
  //       status: "playing",
  //       source: "model"
  //     });
  //   } catch (error) {
  //     console.error("Model request failed:", error);
  //     setState({ status: "idle" });
  //   }
  // };

  const handleSend = async (query: string): Promise<void> => {
    setResponse("");
    setReferences([]);
    setAnswerAudio("");
    setConfidence(null);
    setPagePhase("loading");

    // Trigger the circular visualizer's loading state.
    setState({ status: "loading" });

    try {
      const result = await getAnswer(query);

      setResponse(result.text_answer);
      setReferences(result.references);
      setAnswerAudio(result.audio_base64);
      setConfidence(result.confidence);

      setPagePhase("response");
    } catch (error) {
      setPagePhase("input");
      setState({ status: "idle" });
      throw error;
    }
  };

  // Keep the circular visualizer's label in step with the input phase.
  const handlePhaseChange = (phase: AudioExperiencePhase) => {
    inputPhaseRef.current = phase;

    switch (phase) {
      case "listening":
        setState({ status: "playing", source: "user" });
        break;

      case "transcribing":
        setState({ status: "idle", label: "Understanding..." });
        break;

      case "review":
        setState({ status: "idle", label: "Waiting..." });
        break;

      case "idle":
        setState({ status: "idle" });
        break;

      // "sending" and "sent" are owned by the response screen.
      default:
        break;
    }
  };

  // Reset the entire interaction.
  const handleReset = () => {
    setResponse("");
    setReferences([]);
    setAnswerAudio("");
    setConfidence(null);
    setPagePhase("input");
    setState({ status: "idle" });

    // Reset AudioInputExperience's internal state.
    setExperienceKey((key) => key + 1);
  };

  const handleTryAgain = () => {
    shouldListenRef.current = true;

    setResponse("");
    setReferences([]);
    setAnswerAudio("");
    setConfidence(null);
    setPagePhase("input");
    setExperienceKey((key) => key + 1);
  };
  
  const handleFinish = () => {
    shouldListenRef.current = false;

    setResponse("");
    setReferences([]);
    setAnswerAudio("");
    setConfidence(null);
    setPagePhase("input");
    setState({ status: "idle" });
    setExperienceKey((key) => key + 1);
  };

  // Developer tools: jump straight to any page phase.
  useEffect(() => {
    return onDebugPhase((phase) => {
      shouldListenRef.current = false;

      setResponse("");
      setReferences([]);
      setAnswerAudio("");
      setConfidence(null);
      setExperienceKey((key) => key + 1);

      if (phase === "input") {
        setPagePhase("input");
        setState({ status: "idle" });
        return;
      }

      if (phase === "loading") {
        setPagePhase("loading");
        setState({ status: "loading" });
        return;
      }

      setResponse(DEBUG_ANSWER);
      setReferences(DEBUG_REFERENCES);
      setConfidence("confident");
      setPagePhase("response");
      setState({ status: "idle" });
    });
  }, [setState]);

  // Restart listening when the user comes back through "Try again".
  useEffect(() => {
    if (pagePhase !== "input" || !shouldListenRef.current) return;

    shouldListenRef.current = false;

    const timer = window.setTimeout(() => {
      audioExperienceRef.current?.startListening();
    }, 350);

    return () => window.clearTimeout(timer);
  }, [pagePhase, experienceKey]);

  // A new experienceKey remounts AudioInputExperience at its internal "idle"
  // phase, but it never reports that, so the ref has to follow the remount.
  useEffect(() => {
    inputPhaseRef.current = "idle";
  }, [experienceKey]);

  // Play a random idle prompt when someone steps in front of the sensor, but
  // only on the untouched main screen: input phase, nothing recording.
  useRangeSocket(RANGE_SOCKET_URL, () => {
    if (pagePhase !== "input" || inputPhaseRef.current !== "idle") return;

    void playIdleVoice();
  });

  const showResponse = pagePhase !== "input";

  // Idle -> listening -> review -> thinking all share the calm wash; the answer
  // picks its mood from the backend's confidence.
  const backgroundTheme =
    pagePhase !== "response" || confidence === null
      ? GL_PRESETS.idle
      : GL_PRESETS[confidence];

  return (
    <div className="main-experience">
      <FluidBackgroundGL theme={backgroundTheme} duration={1.8} />
      <AnimatePresence initial={false}>
        {!showResponse ? (
          <motion.div
            key="input"
            className="main-experience__layout"
            variants={panelVariants}
            initial="initial"
            animate="animate"
            exit="exit"
          >
            <Layout
              left={
                <motion.div
                  layoutId="visualizer"
                  className="visualizer-slot"
                  transition={{
                    type: "spring",
                    stiffness: 180,
                    damping: 26,
                    mass: 0.8,
                  }}
                >
                  <Visualizer />
                </motion.div>
              }
              right={
                <motion.div
                  className="layout-placeholder"
                  variants={contentVariants}
                >
                  <AudioInputExperience
                    ref={audioExperienceRef}
                    key={experienceKey}
                    onTranscribe={handleTranscribe}
                    onSend={handleSend}
                    onPhaseChange={handlePhaseChange}
                    onReset={handleReset}
                  />
                </motion.div>
              }
            />
          </motion.div>
        ) : (
          <motion.div
            key="response"
            className="main-experience__layout main-experience__response"
            variants={panelVariants}
            initial="initial"
            animate="animate"
            exit="exit"
          >
            <ResponseScreen
              thinking={pagePhase === "loading"}
              response={response}
              references={references}
              audioBase64={answerAudio}
              onTryAgain={handleTryAgain}
              onFinish={handleFinish}
            />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

{/*<Layout
  left={
    <div className="visualizer-slot">
      <Visualizer />
      <ResponseOverlay text={response} />
    </div>
  }
  right={
    <div className="layout-placeholder">
      <AudioInputExperience
        // isListening={isListening}
        // onStart={startListening}
        // onStop={stopListening}
        onTranscribe={handleTranscribe}
        onSend={handleSend}
        onPhaseChange={handlePhaseChange}
        onReset={handleReset}
      />
    </div>
  }
/>*/}
