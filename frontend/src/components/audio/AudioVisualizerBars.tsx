export default function AudioVisualizerBars() {
  const bars = Array.from({ length: 48 }, (_, i) => {
    const height =
      12 + Math.abs(Math.sin(i * 0.8) * 34) +
      Math.abs(Math.cos(i * 0.3) * 18);

    return { height, delay: i * 0.025 };
  });

  return (
    <div className="audio-bars" aria-hidden="true">
      {bars.map((bar, index) => (
        <span
          key={index}
          style={{
            height: `${bar.height}px`,
            animationDelay: `${bar.delay}s`,
          }}
        />
      ))}
    </div>
  );
}