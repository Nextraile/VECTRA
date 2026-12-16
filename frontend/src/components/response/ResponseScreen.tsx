import Visualizer from "@/features/visualizer/Visualizer";
import ResponseOverlay from "@/components/response/ResponseOverlay";
import MatrixRain from "@/animations/matrix";

interface ResponseScreenProps {
  response: string;
  onTryAgain: () => void;
  onFinish: () => void;
}

export default function ResponseScreen({
  response,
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