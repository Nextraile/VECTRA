import { useEffect, useRef, useState } from "react";

import { FluidBackgroundGL, GL_PRESETS } from "@/components/background/FluidBackgroundGL";
import VisualizerCanvas from "@/components/visualizer/VisualizerCanvas";
import { useCircularVisualizer } from "@/hooks/useCircularVisualizer";
import { useVisualizerContext } from "@/features/visualizer/VisualizerProvider";
import { getAnswer, getPublicStats } from "@/network/api";
import "@/styles/main-v2.css";

import type { AnswerStats } from "@/network/api";

const RECOMMENDATIONS = [
  "Di mana kamar mandi?",
  "Di mana ruang podcast?",
  "Jam buka perpustakaan?",
  "Bolehkah saya menggunakan komputer di perpustakaan?",
];

type V2Design =
  | "split"
  | "split1"
  | "split2"
  | "split3"
  | "focus"
  | "card"
  | "dock";
type V2Phase = "idle" | "thinking" | "answer";

function V2Orb() {
  const { state, analyserRef } = useVisualizerContext();
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useCircularVisualizer({
    canvasRef,
    analyserRef,
    visualizerState: state,
  });

  return (
    <div className="v2-orb">
      <VisualizerCanvas canvasRef={canvasRef} state={state} />
    </div>
  );
}

function formatNumber(value: number | undefined): string {
  return typeof value === "number" ? value.toLocaleString("id-ID") : "-";
}

function formatUpdatedAt(value: string | null | undefined): string {
  if (!value) return "live";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "live"
    : date.toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" });
}

export default function MainV2() {
  const { setState } = useVisualizerContext();
  const [design, setDesign] = useState<V2Design>("split1");
  const [stats, setStats] = useState<AnswerStats | null>(null);
  const [statsError, setStatsError] = useState(false);
  const [phase, setPhase] = useState<V2Phase>("idle");
  const [activeQuestion, setActiveQuestion] = useState<string | null>(null);
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const designParam = new URLSearchParams(window.location.search).get(
      "design"
    );

    if (
      designParam === "split" ||
      designParam === "split1" ||
      designParam === "split2" ||
      designParam === "split3" ||
      designParam === "focus" ||
      designParam === "card" ||
      designParam === "dock"
    ) {
      setDesign(designParam === "split" ? "split1" : designParam);
    }
  }, []);

  useEffect(() => {
    let alive = true;

    getPublicStats()
      .then((result) => {
        if (alive) {
          setStats(result);
          setStatsError(false);
        }
      })
      .catch(() => {
        if (alive) setStatsError(true);
      });

    return () => {
      alive = false;
    };
  }, []);

  const ask = async (question: string) => {
    if (phase === "thinking") return;

    setActiveQuestion(question);
    setAnswer("");
    setError(null);
    setPhase("thinking");
    setState({ status: "loading" });

    try {
      const result = await getAnswer(question);
      setAnswer(result.text_answer);
      setPhase("answer");
      setState({ status: "idle" });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not reach the assistant."
      );
      setPhase("idle");
      setState({ status: "idle" });
    }
  };

  const shellClass = `v2-shell v2-shell--${design}`;
  const busy = phase === "thinking";

  return (
    <div className={shellClass} data-design={design}>
      <FluidBackgroundGL theme={GL_PRESETS.idle} duration={1.8} />

      <div className="v2-brand">
        <span className="v2-brand__dot" aria-hidden="true" />
        VECTRA · V2 Preview
      </div>

      <div className="v2-content">
        <div className="v2-content__inner">
          <h1 className="v2-heading">
            UNDIP Library Virtual Assistant
          </h1>

          <p className="v2-subtitle">
            Ask about collections, rooms, services, and library information.
          </p>

          <button
            type="button"
            className="v2-cta"
            onClick={() => void ask(RECOMMENDATIONS[0])}
            disabled={busy}
          >
            Ask AI Assistant
          </button>

          <div className="v2-quick">
            <span className="v2-section-label">Quick questions</span>
            <div
              className={
                design === "dock" ? "v2-chips v2-chips--scroll" : "v2-chips"
              }
              aria-label="Recommended questions"
            >
              {RECOMMENDATIONS.map((question) => (
                <button
                  key={question}
                  type="button"
                  className="v2-chip"
                  onClick={() => void ask(question)}
                  disabled={busy}
                >
                  {question}
                </button>
              ))}
            </div>
          </div>

          {phase === "thinking" && (
            <p className="v2-thinking" role="status">
              THINKING ABOUT YOUR REQUEST...
            </p>
          )}

          {error && (
            <div className="v2-response" role="alert">
              {error}
            </div>
          )}

          {phase === "answer" && activeQuestion && (
            <div className="v2-response">
              <strong>{activeQuestion}</strong>
              <br />
              {answer}
            </div>
          )}

          <aside className="v2-stats" aria-label="Assistant statistics">
            <div className="v2-stat">
              <span className="v2-stat__label">Total questions</span>
              <span className="v2-stat__value">
                {statsError ? "-" : formatNumber(stats?.total_count)}
              </span>
            </div>
            <div className="v2-stat">
              <span className="v2-stat__label">Confident</span>
              <span className="v2-stat__value">
                {statsError ? "-" : formatNumber(stats?.confident_count)}
              </span>
            </div>
            <div className="v2-stat">
              <span className="v2-stat__label">Unsure</span>
              <span className="v2-stat__value">
                {statsError ? "-" : formatNumber(stats?.unsure_count)}
              </span>
            </div>
            <span className="sr-only">
              Updated {formatUpdatedAt(stats?.updated_at)}
            </span>
          </aside>
        </div>
      </div>

      <div className="v2-orb-slot">
        <V2Orb />
      </div>
    </div>
  );
}
