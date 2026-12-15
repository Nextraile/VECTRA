import Visualizer from "@/features/visualizer/Visualizer";
import Layout from "@/layouts/Layout";

export default function Main() {
  return (
    <Layout
      left={
        <div className="visualizer-slot">
          <Visualizer />
        </div>
      }
    />
  );
}
