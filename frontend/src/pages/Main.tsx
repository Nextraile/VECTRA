import { useRef, useState } from "react";
import Visualizer from "@/features/visualizer/Visualizer";
import { useVisualizerContext } from "@/features/visualizer/VisualizerProvider";
import Layout from "@/layouts/Layout";
import AudioInputExperience, { AudioInputExperienceHandle } from "@/components/audio/AudioInputExperience";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";
import ResponseScreen from "@/components/response/ResponseScreen";

gsap.registerPlugin(useGSAP);

type PagePhase = "input" | "loading" | "response";

export default function Main() {
  // const response = "I found several books about artificial intelligence in our library collection.";
  const [pagePhase, setPagePhase] = useState<PagePhase>("input");
  const [response, setResponse] = useState("");
  const [experienceKey, setExperienceKey] = useState(0);

  const { setState } = useVisualizerContext();

  const inputLayoutRef = useRef<HTMLDivElement>(null);
  const responseLayoutRef = useRef<HTMLDivElement>(null);
  const initializedRef = useRef(false);
  const shouldListenRef = useRef(false);

  const audioExperienceRef = useRef<AudioInputExperienceHandle>(null);

  // // Called when transcription is complete.
  // const handleTranscription = async (audio: Blob) => {
  //   // Replace with your backend transcription request.
  //   // Expected result: transcribed text.
  //   return "Can you help me find books about artificial intelligence?";
  // };

  // Replace this mock with your transcription backend.
  const handleTranscribe = async (audio: Blob): Promise<string> => {
    console.info("Audio ready for transcription:", {
      type: audio.type,
      size: audio.size,
    });

    // Example:
    // return await transcribeAudio(audio);

    return "Can you help me find books about artificial intelligence and machine learning?";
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

  // Replace this mock with your AI model backend.
  const handleSend = async (query: string): Promise<void> => {
    setResponse("");
    setPagePhase("loading");

    // Trigger the circular visualizer's loading state.
    setState({ status: "loading" });

    try {
      console.info("Sending query:", query);

      // Example:
      // const result = await askModel(query);

      // Replace this later with your actual model request.
      const result = {
        text: "I found several books about artificial intelligence in our library collection.",
      };

      setResponse(result.text);

      setPagePhase("response");
      // Trigger the model's speaking state.
      setState({
        status: "playing",
        source: "model",
      });
    } catch (error) {
      setPagePhase("input");
      setState({ status: "idle" });
      throw error;
    }
  };

  // User starts or stops speaking.
  const handleListeningChange = (isListening: boolean) => {
    setState(
      isListening
        ? { status: "playing", source: "user" }
        : { status: "idle" }
    );
  };

  // Reset the entire interaction.
  const handleReset = () => {
    setResponse("");
    setPagePhase("input");
    setState({ status: "idle" });

    // Reset AudioInputExperience's internal state.
    setExperienceKey((key) => key + 1);
  };

  const handleTryAgain = () => {
    shouldListenRef.current = true;
  
    setResponse("");
    setPagePhase("input");
    setExperienceKey((key) => key + 1);
  };
  
  const handleFinish = () => {
    shouldListenRef.current = false;
  
    setResponse("");
    setPagePhase("input");
    setState({ status: "idle" });
    setExperienceKey((key) => key + 1);
  };

  useGSAP(
    () => {
      const input = inputLayoutRef.current;
      const output = responseLayoutRef.current;

      if (!input || !output) return;

      // INITIAL STATE
      if (!initializedRef.current) {
        gsap.set(input, {
          autoAlpha: 1,
          y: 0,
        });

        gsap.set(output, {
          autoAlpha: 0,
          y: 20,
          pointerEvents: "none",
        });

        initializedRef.current = true;
        return;
      }

      // SHOW RESPONSE LAYOUT
      if (pagePhase === "response") {
        const timeline = gsap.timeline();

        timeline.to(input, {
          autoAlpha: 0,
          y: -20,
          duration: 0.45,
          ease: "power2.in",
          pointerEvents: "none",
        });

        timeline.to(
          output,
          {
            autoAlpha: 1,
            y: 0,
            duration: 0.65,
            ease: "power3.out",
            pointerEvents: "auto",
          },
          "-=0.1"
        );

        timeline.call(() => {
          setState({
            status: "playing",
            source: "model",
          });
        });
      }

      // RETURN TO INPUT LAYOUT
      if (pagePhase === "input") {
        const timeline = gsap.timeline();

        timeline.to(output, {
          autoAlpha: 0,
          y: 20,
          duration: 0.35,
          ease: "power2.in",
          pointerEvents: "none",
        });

        timeline.to(
          input,
          {
            autoAlpha: 1,
            y: 0,
            duration: 0.55,
            ease: "power3.out",
            pointerEvents: "auto",
          },
          "-=0.1"
        );

        // Wait for the newly mounted component before starting.
        timeline.call(() => {
          if (!shouldListenRef.current) return;
      
          // Consume the request so it cannot run twice.
          shouldListenRef.current = false;
      
          audioExperienceRef.current?.startListening();
        });
      }
    },
    {
      scope: inputLayoutRef,
      dependencies: [pagePhase],
      revertOnUpdate: false,
    }
  );

  return (

    <div className="main-experience">
      {/* ORIGINAL INPUT LAYOUT */}
      <div
        ref={inputLayoutRef}
        className="main-experience__layout"
      >
        <Layout
          left={
            <div className="visualizer-slot">
              <Visualizer />
            </div>
          }
          right={
            <div className="layout-placeholder">
              <AudioInputExperience
                ref={audioExperienceRef}
                key={experienceKey}
                onTranscribe={handleTranscribe}
                onSend={handleSend}
                onListeningChange={handleListeningChange}
                onReset={handleReset}
              />
            </div>
          }
        />
      </div>

      {/* MODEL RESPONSE LAYOUT */}
      <div
        ref={responseLayoutRef}
        className="main-experience__layout main-experience__response"
      >
        <ResponseScreen
          response={response}
          onTryAgain={handleTryAgain}
          onFinish={handleFinish}
        />
      </div>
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
        onListeningChange={handleListeningChange}
        onReset={handleReset}
      />
    </div>
  }
/>*/}
