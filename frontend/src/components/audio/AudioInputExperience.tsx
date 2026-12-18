import { useEffect, useRef, useState, forwardRef, useImperativeHandle } from "react";
import { Mic, Square, Send, RotateCcw } from "lucide-react";
import { gsap } from "gsap";
import { useVisualizerContext } from "@/features/visualizer/VisualizerProvider";
import { useGSAP } from "@gsap/react";

import "@/styles/audio.css";

gsap.registerPlugin(useGSAP);

// interface AudioInputExperienceProps {
//   isListening: boolean;
//   onStart: () => void;
//   onStop: () => void;
//   onSend?: (transcript: string) => void;
// }

export interface AudioInputExperienceHandle {
  startListening: () => Promise<void>;
}

export type AudioExperiencePhase =
  | "idle"
  | "listening"
  | "transcribing"
  | "review"
  | "sending"
  | "sent";

interface AudioInputExperienceProps {
  onTranscribe: (audio: Blob) => Promise<string>;
  onSend: (query: string) => Promise<void>;
  onPhaseChange: (phase: AudioExperiencePhase) => void;
  onReset: () => void;
  autoStartListening?: boolean;
}

const BAR_COUNT = 64;

// Voice activity detection: stop recording once speech has been heard and
// the microphone has stayed quiet for a while.
const VAD_SPEECH_THRESHOLD = 0.02;
const VAD_SILENCE_MS = 1500;
const VAD_MIN_SPEECH_MS = 250;

const AudioInputExperience = forwardRef<
  AudioInputExperienceHandle,
  AudioInputExperienceProps
>(function AudioInputExperience(props, ref) {
  const {
    onTranscribe,
    onSend,
    onPhaseChange,
    onReset,
  } = props;
  // const containerRef = useRef<HTMLDivElement>(null);
  // const idleRef = useRef<HTMLDivElement>(null);
  // const activeRef = useRef<HTMLDivElement>(null);
  // const liveRef = useRef<HTMLDivElement>(null);
  // const transcriptRef = useRef<HTMLDivElement>(null);

  // const barsRef = useRef<(HTMLSpanElement | null)[]>([]);
  // const streamRef = useRef<MediaStream | null>(null);

  // const initializedRef = useRef(false);

  // const [phase, setPhase] = useState<AudioExperiencePhase>("idle");
  // const [transcript, setTranscript] = useState("");
  // const [error, setError] = useState("");

  const { analyserRef } = useVisualizerContext();

  const containerRef = useRef<HTMLDivElement>(null);
  const idleRef = useRef<HTMLDivElement>(null);
  const activeRef = useRef<HTMLDivElement>(null);

  const barsRef = useRef<(HTMLSpanElement | null)[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  // Guards against a second start while getUserMedia is still pending
  // (phase only changes after the await resolves).
  const startingRef = useRef(false);

  const initializedRef = useRef(false);
  const previousPhaseRef = useRef<AudioExperiencePhase>("idle");

  const [phase, setPhase] = useState<AudioExperiencePhase>("idle");
  const [transcript, setTranscript] = useState("");
  const [error, setError] = useState("");

  // Stop all microphone tracks.
  const stopMicrophone = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  };

  // Start microphone and audio recording.
  const handleStart = async () => {
    if (phase !== "idle" || startingRef.current) return;
    startingRef.current = true;

    setError("");
    setTranscript("");

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      streamRef.current = stream;
      chunksRef.current = [];

      const mimeTypes = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
      ];

      const supportedType = mimeTypes.find((type) =>
        MediaRecorder.isTypeSupported(type)
      );

      const recorder = supportedType
        ? new MediaRecorder(stream, { mimeType: supportedType })
        : new MediaRecorder(stream);

      recorderRef.current = recorder;

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.start();

      setPhase("listening");
      onPhaseChange("listening");
    } catch (error) {
      console.error("Microphone access failed:", error);
      stopMicrophone();
      setError("Microphone access is unavailable. Please check your permissions.");
    } finally {
      startingRef.current = false;
    }
  };

  useImperativeHandle(ref, () => ({
    startListening: handleStart,
  }));
  
  // Request microphone permission.
  // const handleStart = async () => {
  //   if (phase !== "idle") return;

  //   setError("");

  //   try {
  //     const stream = await navigator.mediaDevices.getUserMedia({
  //       audio: {
  //         echoCancellation: true,
  //         noiseSuppression: true,
  //         autoGainControl: true,
  //       },
  //     });

  //     streamRef.current = stream;

  //     setPhase("listening");
  //     onStart();
  //   } catch (error) {
  //     console.error("Microphone access failed:", error);
  //     setError("Microphone access is unavailable. Please check your permissions.");
  //   }
  // };

  const handleStop = async () => {
    const recorder = recorderRef.current;

    if (!recorder || recorder.state !== "recording") return;

    setError("");
    setPhase("transcribing");
    onPhaseChange("transcribing");
    try {
      const audioBlob = await new Promise<Blob>((resolve, reject) => {
        recorder.addEventListener(
          "stop",
          () => {
            const blob = new Blob(chunksRef.current, {
              type: recorder.mimeType || chunksRef.current[0]?.type || "audio/webm",
            });

            resolve(blob);
          },
          { once: true }
        );

        recorder.addEventListener(
          "error",
          () => reject(new Error("Audio recording failed.")),
          { once: true }
        );

        recorder.stop();
      });

      stopMicrophone();
      recorderRef.current = null;

      if (!audioBlob.size) {
        throw new Error("The audio recording is empty.");
      }

      const result = await onTranscribe(audioBlob);

      setTranscript(result);
      setPhase("review");
      onPhaseChange("review");
    } catch (error) {
      stopMicrophone();
      recorderRef.current = null;

      setError(
        error instanceof Error
          ? error.message
          : "Unable to transcribe your audio. Please try again."
      );
      setPhase("idle");
      onPhaseChange("idle");
    }
  };

  // Stop microphone and prepare a mock transcript.
  // const handleStop = () => {
  //   if (phase !== "listening") return;

  //   streamRef.current?.getTracks().forEach((track) => track.stop());
  //   streamRef.current = null;

  //   setTranscript(MOCK_TRANSCRIPT);
  //   setPhase("review");

  //   onStop();
  // };

  // Submit the reviewed transcript to the model.
  const handleSend = async () => {
    if (phase !== "review" || !transcript.trim()) return;

    setError("");
    setPhase("sending");
    onPhaseChange("sending");

    try {
      await onSend(transcript.trim());
      setPhase("sent");
    } catch (error) {
      setError(
        error instanceof Error
          ? error.message
          : "Unable to process your request. Please try again."
      );
      setPhase("review");
      onPhaseChange("review");
    }
  };

  // Reset the interface for another request.
  const handleReset = () => {
    setTranscript("");
    setError("");
    setPhase("idle");
    onPhaseChange("idle");
    onReset();
  };

  // Placeholder for backend integration.
  // const handleSend = () => {
  //   if (phase !== "review" || !transcript.trim()) return;

  //   console.info("Sending transcript to backend:", transcript);

  //   // Replace this with your actual backend request later.
  //   onSend?.(transcript);

  //   setPhase("sent");
  // };

  // Connect microphone to Web Audio API.
  // useEffect(() => {
  //   const stream = streamRef.current;

  //   if (!stream || phase !== "listening") return;

  //   const audioContext = new AudioContext();
  //   const analyser = audioContext.createAnalyser();

  //   analyser.fftSize = 256;
  //   analyser.smoothingTimeConstant = 0.75;

  //   const source = audioContext.createMediaStreamSource(stream);

  //   source.connect(analyser);

  //   const frequencyData = new Uint8Array(analyser.frequencyBinCount);

  //   let animationFrame = 0;

  //   const updateBars = () => {
  //     analyser.getByteFrequencyData(frequencyData);

  //     const binCount = frequencyData.length;

  //     barsRef.current.forEach((bar, index) => {
  //       if (!bar) return;

  //       const binIndex = Math.floor(
  //         (index / BAR_COUNT) * binCount * 0.75
  //       );

  //       const level = frequencyData[binIndex] / 255;

  //       // Minimum height keeps the waveform visible while quiet.
  //       const scale = 0.15 + level * 3.8;

  //       bar.style.transform = `scaleY(${scale})`;
  //     });

  //     animationFrame = requestAnimationFrame(updateBars);
  //   };

  //   const startAudio = async () => {
  //     try {
  //       if (audioContext.state === "suspended") {
  //         await audioContext.resume();
  //       }

  //       updateBars();
  //     } catch (error) {
  //       console.error("Audio context failed:", error);
  //     }
  //   };

  //   void startAudio();

  //   return () => {
  //     cancelAnimationFrame(animationFrame);
  //     source.disconnect();
  //     analyser.disconnect();
  //     void audioContext.close();
  //   };
  // }, [phase]);

  useEffect(() => {
    const stream = streamRef.current;

    if (!stream || phase !== "listening") return;

    const audioContext = new AudioContext();
    const analyser = audioContext.createAnalyser();

    analyser.fftSize = 256;
    analyser.smoothingTimeConstant = 0.75;

    const source = audioContext.createMediaStreamSource(stream);
    source.connect(analyser);

    // Let the circular visualizer react to the live microphone too.
    analyserRef.current = analyser;

    const frequencyData = new Uint8Array(analyser.frequencyBinCount);
    const timeData = new Uint8Array(analyser.fftSize);

    let animationFrame = 0;
    let cancelled = false;
    let speechStartedAt = 0;
    let silenceStartedAt = 0;
    let stopped = false;

    // Simple energy-based VAD: once speech has been heard, end the
    // recording after a short stretch of silence.
    const detectVoiceActivity = (now: number) => {
      analyser.getByteTimeDomainData(timeData);

      let sum = 0;

      for (let i = 0; i < timeData.length; i++) {
        const sample = (timeData[i] - 128) / 128;
        sum += sample * sample;
      }

      const rms = Math.sqrt(sum / timeData.length);

      if (rms >= VAD_SPEECH_THRESHOLD) {
        if (!speechStartedAt) speechStartedAt = now;
        silenceStartedAt = 0;
        return;
      }

      if (!speechStartedAt || now - speechStartedAt < VAD_MIN_SPEECH_MS) return;

      if (!silenceStartedAt) silenceStartedAt = now;

      if (!stopped && now - silenceStartedAt >= VAD_SILENCE_MS) {
        stopped = true;
        void handleStop();
      }
    };

    const updateBars = () => {
      analyser.getByteFrequencyData(frequencyData);
      detectVoiceActivity(performance.now());

      const binCount = frequencyData.length;

      barsRef.current.forEach((bar, index) => {
        if (!bar) return;

        const binIndex = Math.floor(
          (index / BAR_COUNT) * binCount * 0.75
        );

        const level = frequencyData[binIndex] / 255;
        const scale = 0.15 + level * 3.8;

        bar.style.transform = `scaleY(${scale})`;
      });

      animationFrame = requestAnimationFrame(updateBars);
    };

    const startAudio = async () => {
      try {
        if (audioContext.state === "suspended") {
          await audioContext.resume();
        }

        if (cancelled) return;
        updateBars();
      } catch (error) {
        console.error("Audio context failed:", error);
      }
    };

    void startAudio();

    return () => {
      cancelled = true;
      cancelAnimationFrame(animationFrame);
      source.disconnect();
      analyser.disconnect();

      if (analyserRef.current === analyser) analyserRef.current = null;

      void audioContext.close();
    };
  }, [phase, analyserRef]);

  // Clean up microphone and recorder on unmount.
  useEffect(() => {
    return () => {
      const recorder = recorderRef.current;

      if (recorder?.state === "recording") {
        recorder.stop();
      }

      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    };
  }, []);

  // Stop microphone tracks if the component unmounts.
  // useEffect(() => {
  //   return () => {
  //     streamRef.current?.getTracks().forEach((track) => track.stop());
  //     streamRef.current = null;
  //   };
  // }, []);

  // Animate interface transitions.
  // useGSAP(
  //   () => {
  //     const idle = idleRef.current;
  //     const active = activeRef.current;
  //     const live = liveRef.current;
  //     const result = transcriptRef.current;

  //     if (!idle || !active || !live || !result) return;

  //     if (!initializedRef.current) {
  //       gsap.set(idle, {
  //         autoAlpha: phase === "idle" ? 1 : 0,
  //       });

  //       gsap.set(active, {
  //         autoAlpha: phase === "idle" ? 0 : 1,
  //       });

  //       gsap.set(live, {
  //         autoAlpha: phase === "listening" ? 1 : 0,
  //       });

  //       gsap.set(result, {
  //         autoAlpha:
  //           phase === "review" || phase === "sent" ? 1 : 0,
  //       });

  //       initializedRef.current = true;
  //       return;
  //     }

  //     const timeline = gsap.timeline();

  //     if (phase === "idle") {
  //       timeline.to(active, {
  //         autoAlpha: 0,
  //         y: -15,
  //         duration: 0.35,
  //         ease: "power2.in",
  //       });

  //       timeline.fromTo(
  //         idle,
  //         { autoAlpha: 0, y: 20 },
  //         {
  //           autoAlpha: 1,
  //           y: 0,
  //           duration: 0.7,
  //           ease: "power3.out",
  //         }
  //       );
  //     } else if (phase === "listening") {
  //       timeline.to(idle, {
  //         autoAlpha: 0,
  //         y: -15,
  //         duration: 0.35,
  //         ease: "power2.in",
  //       });

  //       timeline.fromTo(
  //         active,
  //         { autoAlpha: 0, y: 20 },
  //         {
  //           autoAlpha: 1,
  //           y: 0,
  //           duration: 0.7,
  //           ease: "power3.out",
  //         }
  //       );

  //       timeline.fromTo(
  //         live,
  //         { autoAlpha: 0 },
  //         { autoAlpha: 1, duration: 0.35 },
  //         "<0.2"
  //       );
  //     } else if (phase === "review") {
  //       timeline.to(live, {
  //         autoAlpha: 0,
  //         duration: 0.25,
  //       });

  //       timeline.fromTo(
  //         result,
  //         { autoAlpha: 0, y: 10 },
  //         {
  //           autoAlpha: 1,
  //           y: 0,
  //           duration: 0.5,
  //           ease: "power3.out",
  //         }
  //       );
  //     } else if (phase === "sent") {
  //       timeline.to(result, {
  //         autoAlpha: 1,
  //         duration: 0.2,
  //       });
  //     }

  //     return () => timeline.kill();
  //   },
  //   {
  //     scope: containerRef,
  //     dependencies: [phase],
  //     revertOnUpdate: false,
  //   }
  // );

  useGSAP(() => {
    const idle = idleRef.current;
    const active = activeRef.current;

    if (!idle || !active) return;

    if (!initializedRef.current) {
      gsap.set(idle, {
        autoAlpha: phase === "idle" ? 1 : 0,
      });

      gsap.set(active, {
        autoAlpha: phase === "idle" ? 0 : 1,
      });

      initializedRef.current = true;
      previousPhaseRef.current = phase;
      return;
    }

    const wasIdle = previousPhaseRef.current === "idle";
    const isIdle = phase === "idle";

    if (wasIdle && !isIdle) {
      gsap.timeline()
        .to(idle, {
          autoAlpha: 0,
          y: -15,
          duration: 0.35,
          ease: "power2.in",
        })
        .fromTo(
          active,
          { autoAlpha: 0, y: 20 },
          {
            autoAlpha: 1,
            y: 0,
            duration: 0.7,
            ease: "power3.out",
          }
        );
    } else if (!wasIdle && isIdle) {
      gsap.timeline()
        .to(active, {
          autoAlpha: 0,
          y: -15,
          duration: 0.35,
          ease: "power2.in",
        })
        .fromTo(
          idle,
          { autoAlpha: 0, y: 20 },
          {
            autoAlpha: 1,
            y: 0,
            duration: 0.7,
            ease: "power3.out",
          }
        );
    }

    previousPhaseRef.current = phase;
  },
    {
      scope: containerRef,
      dependencies: [phase],
      revertOnUpdate: false,
    });

  const instruction = {
    listening: {
      label: "VOICE INPUT",
      heading: "What would you like to discover?",
      description: "Speak naturally. I'm listening to your request.",
    },
    transcribing: {
      label: "TRANSCRIPTION",
      heading: "Converting your speech...",
      description: "Please wait while we process your audio.",
    },
    review: {
      label: "TRANSCRIPTION",
      heading: "Is this what you said?",
      description: "Review your transcribed request before sending.",
    },
    sending: {
      label: "AI PROCESSING",
      heading: "Thinking about your request...",
      description: "Please wait while the assistant prepares a response.",
    },
    sent: {
      label: "COMPLETE",
      heading: "Your request has been processed.",
      description: "The assistant has finished generating a response.",
    },
  } as const;

  const currentInstruction =
    phase === "idle" ? null : instruction[phase];

  return (
    <div ref={containerRef} className="audio-experience">

      {/* IDLE */}
      <div
        ref={idleRef}
        // className={`audio-experience__idle ${
        //   phase !== "idle" ? "is-hidden" : ""
        // }`}
        className="audio-experience__idle"
      >
        <h1>UNDIP LIBRARY VIRTUAL ASSISTANT</h1>

        <p>
          The UNDIP Library Virtual Assistant is an AI-powered digital
          assistant designed to help you discover books, explore library
          collections, and access library information quickly and easily.
        </p>

        <button
          type="button"
          onClick={handleStart}
          className="audio-cta"
        >
          <span>Ask AI Assistant</span>
          <Mic size={16} aria-hidden="true" />
        </button>

        {error && (
          <p className="audio-error" role="alert">
            {error}
          </p>
        )}
      </div>

      {/* ACTIVE EXPERIENCE */}
      <div
        ref={activeRef}
        // className={`audio-experience__active ${
        //   phase === "idle" ? "is-hidden" : ""
        // }`}
        className="audio-experience__active"
      >
        {currentInstruction && (
          <header className="audio-instruction">
            <span className="audio-instruction__label">
              {currentInstruction.label}
            </span>

            <h2>{currentInstruction.heading}</h2>
            <p>{currentInstruction.description}</p>
          </header>
        )}
        {/*<header className="audio-instruction">
          <span className="audio-instruction__label">
            {phase === "listening" ? "VOICE INPUT" : "TRANSCRIPTION"}
          </span>

          <h2>
            {phase === "listening"
              ? "What would you like to discover?"
              : phase === "sent"
                ? "Your query has been submitted."
                : "Is this what you said?"}
          </h2>

          <p>
            {phase === "listening"
              ? "Speak naturally. I'm listening to your request."
              : phase === "sent"
                ? "This is a demonstration of the submission state."
                : "Review your transcribed request before sending."}
          </p>
        </header>*/}

        {/* LIVE MICROPHONE BARS */}
        {/*<div className="audio-visual-state">
          <div
            ref={liveRef}
            className="audio-bar-visualizer"
            aria-label="Live microphone waveform"
          >
            {Array.from({ length: BAR_COUNT }, (_, index) => (
              <span
                key={index}
                ref={(element) => {
                  barsRef.current[index] = element;
                }}
              />
            ))}
          </div>

          <div
            ref={transcriptRef}
            className="audio-transcript"
          >
            <textarea
              value={transcript}
              onChange={(event) => setTranscript(event.target.value)}
              placeholder="Your transcribed query will appear here..."
              aria-label="Edit your transcribed query"
              className="audio-transcript__input"
              rows={3}
              disabled={phase === "sent"}
            />

            {phase === "sent" && (
              <span className="audio-transcript__status">
                DEMO SUBMISSION COMPLETE
              </span>
            )}
          </div>
        </div>*/}

        {/* LIVE MICROPHONE BARS */}
        <div className="audio-visual-state">
          {phase === "listening" && (
            <div
              className="audio-bar-visualizer"
              aria-label="Live microphone waveform"
            >
              {Array.from({ length: BAR_COUNT }, (_, index) => (
                <span
                  key={index}
                  ref={(element) => {
                    barsRef.current[index] = element;
                  }}
                />
              ))}
            </div>
          )}

          {/* TRANSCRIPTION / MODEL LOADING */}
          {(phase === "transcribing" || phase === "sending") && (
            <div className="audio-loading" role="status">
              <span className="audio-loading__indicator" />

              <span>
                {phase === "transcribing"
                  ? "CONVERTING SPEECH TO TEXT..."
                  : "PROCESSING YOUR REQUEST..."}
              </span>
            </div>
          )}

          {/* TRANSCRIPT REVIEW */}
          {phase === "review" && (
            <div className="audio-transcript">
              <textarea
                value={transcript}
                onChange={(event) => setTranscript(event.target.value)}
                placeholder="Your transcribed query will appear here..."
                aria-label="Edit your transcribed query"
                className="audio-transcript__input"
                rows={3}
              />
            </div>
          )}

          {/* COMPLETED */}
          {phase === "sent" && (
            <span className="audio-transcript__status">
              REQUEST SUBMITTED
            </span>
          )}
        </div>

        {/*
        <div className="audio-controls">
          {phase === "listening" ? (
            <button
              type="button"
              onClick={handleStop}
              aria-label="Stop listening"
              className="audio-stop-button"
            >
              <Square size={19} />
            </button>
          ) : phase === "review" ? (
            <button
              type="button"
              onClick={handleSend}
              aria-label="Send transcript"
              className="audio-stop-button"
            >
              <Send size={19} />
            </button>
          ) : null}
        </div>*/}
        {/* ACTIONS */}
        <div className="audio-controls">
          {phase === "listening" && (
            <button
              type="button"
              onClick={handleStop}
              aria-label="Stop recording"
              className="audio-stop-button"
            >
              <Square size={19} />
            </button>
          )}

          {phase === "review" && (
            <button
              type="button"
              onClick={handleSend}
              disabled={!transcript.trim()}
              aria-label="Send transcript"
              className="audio-stop-button"
            >
              <Send size={19} />
            </button>
          )}

          {phase === "sent" && (
            <button
              type="button"
              onClick={handleReset}
              aria-label="Start another request"
              className="audio-stop-button"
            >
              <RotateCcw size={19} />
            </button>
          )}
        </div>

        {error && phase !== "idle" && (
          <p className="audio-error" role="alert">
            {error}
          </p>
        )}
      </div>
    </div>
  );
});

export default AudioInputExperience;