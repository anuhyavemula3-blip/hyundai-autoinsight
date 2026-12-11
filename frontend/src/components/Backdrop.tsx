import { useRef, useState, type PointerEvent } from "react";

/* Real photography behind the sign-in panel. If a licensed IONIQ 5 driving clip is dropped in as
   public/media/ioniq5.mp4 it plays automatically over the still; otherwise the still slowly pushes in. */
export function Backdrop() {
  const root = useRef<HTMLDivElement>(null);
  const [video, setVideo] = useState(true);
  const onMove = (e: PointerEvent<HTMLDivElement>) => {
    const el = root.current;
    if (!el) return;
    el.style.setProperty("--px", String((e.clientX / window.innerWidth - 0.5) * 2));
    el.style.setProperty("--py", String((e.clientY / window.innerHeight - 0.5) * 2));
  };
  return (
    <div ref={root} className="backdrop" onPointerMove={onMove} aria-hidden="true">
      <div className="backdrop-media">
        <img src="/media/ioniq5-day.jpg" alt="" decoding="async" />
        {video && (
          <video src="/media/ioniq5.mp4" poster="/media/ioniq5-day.jpg" autoPlay muted loop playsInline preload="metadata"
            onError={() => setVideo(false)} onLoadedData={(e) => e.currentTarget.classList.add("on")} />
        )}
      </div>
      <div className="backdrop-grade" />
      <div className="backdrop-grain" />
    </div>
  );
}
