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
      <section className="layout-left">
        {left}
      </section>

      <section className="layout-right">
        {right}
      </section>
    </main>
  );
}
