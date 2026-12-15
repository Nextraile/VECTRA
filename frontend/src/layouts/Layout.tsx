import type { ReactNode } from "react";
import "@/styles/layout.css";

interface AssistantLayoutProps {
  left: ReactNode;
  right?: ReactNode;
}

export default function AssistantLayout({
  left,
  right,
}: AssistantLayoutProps) {
  return (
    <main className="layout">
      <section className="layout-visualizer">
        {left}
      </section>

      <section className="layout-workspace">
        {right ?? (
          <div className="layout-placeholder">
            <span>WORKSPACE</span>
            <p>Your content will appear here.</p>
          </div>
        )}
      </section>
    </main>
  );
}
