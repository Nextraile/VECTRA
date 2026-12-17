import Visualizer from "@/features/visualizer/Visualizer";
import ResponseOverlay from "@/components/response/ResponseOverlay";
import MatrixRain from "@/animations/matrix";
import type { Reference } from "@/types/api";

interface ResponseScreenProps {
  response: string;
  references?: Reference[];
  audioBase64?: string;
  onTryAgain: () => void;
  onFinish: () => void;
}

export default function ResponseScreen({
  response,
  references = [],
  audioBase64 = "",
  onTryAgain,
  onFinish,
}: ResponseScreenProps) {
  return (
    <main className="response-screen">
      <MatrixRain columns={35} className="response-screen__matrix" />

      <div className="response-screen__content">
        <div className="response-screen__visualizer">
          <Visualizer />

          <div className="response-screen__response">
            <ResponseOverlay text={response} />

            {audioBase64 && (
              <audio
                className="response-screen__audio"
                controls
                autoPlay
                src={`data:audio/wav;base64,${audioBase64}`}
              />
            )}

            {references.length > 0 && (
              <div className="response-screen__references">
                <span className="response-screen__references-label">
                  REFERENCES
                </span>
                <ul>
                  {references.map((reference, index) => (
                    <li key={`${reference.source}-${index}`}>
                      <span className="response-screen__reference-question">
                        {reference.question}
                      </span>
                      <span className="response-screen__reference-source">
                        {reference.source}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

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
          </div>
        </div>
      </div>
    </main>
  );
}