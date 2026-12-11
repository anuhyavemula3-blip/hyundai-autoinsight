import { useEffect, useRef, useState, type PointerEvent } from "react";

type Theme = "light" | "dark";
const readTheme = (): Theme => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");

/* Theme-based driving footage: public/media/ioniq5-light.mp4 (daylight mountain road) and
   public/media/ioniq5-dark.mp4 (evening city). Each is optional; while a file is missing, or under
   reduced motion, the licensed still photograph stays in place. */
export function Backdrop() {
  const root = useRef<HTMLDivElement>(null);
  const [theme, setTheme] = useState<Theme>(readTheme);
  const [bad, setBad] = useState<Record<Theme, boolean>>({ light: false, dark: false });
  const [ready, setReady] = useState<Record<Theme, boolean>>({ light: false, dark: false });

  useEffect(() => {
    const mo = new MutationObserver(() => setTheme(readTheme()));
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => mo.disconnect();
  }, []);

  const onMove = (e: PointerEvent<HTMLDivElement>) => {
    const el = root.current;
    if (!el) return;
    el.style.setProperty("--px", String((e.clientX / window.innerWidth - 0.5) * 2));
    el.style.setProperty("--py", String((e.clientY / window.innerHeight - 0.5) * 2));
  };

  return (
    <div ref={root} className="backdrop" onPointerMove={onMove} aria-hidden="true">
      <div className="backdrop-media">
        <img src="/media/ioniq5-day.jpg" alt="" decoding="async" style={{ opacity: ready[theme] ? 0 : 1 }} />
        {(["light", "dark"] as Theme[]).map((t) =>
          t === theme && !bad[t] ? (
            <video key={t} src={`/media/ioniq5-${t}.mp4`} poster="/media/ioniq5-day.jpg" autoPlay muted loop playsInline preload="auto"
              className={ready[t] ? "on" : ""} onError={() => setBad((b) => ({ ...b, [t]: true }))}
              onCanPlay={() => setReady((r) => ({ ...r, [t]: true }))} />
          ) : null,
        )}
      </div>
      <div className="backdrop-grade" />
      <div className="backdrop-grain" />
    </div>
  );
}
