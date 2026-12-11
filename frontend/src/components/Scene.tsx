import { useEffect, useRef, type PointerEvent, type ReactNode } from "react";

/* ------------------------------------------------------------------ light trails (canvas) */

type Streak = { x: number; y: number; len: number; v: number; th: number; hue: number; a: number };
type Bokeh = { x: number; y: number; r: number; v: number; hue: number; a: number };

function Trails({ calm }: { calm?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let w = 0, h = 0, raf = 0, last = performance.now(), visible = true;
    let light = document.documentElement.dataset.theme === "light";
    const mo = new MutationObserver(() => { light = document.documentElement.dataset.theme === "light"; });
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    let streaks: Streak[] = [];
    let bokeh: Bokeh[] = [];

    const rnd = (a: number, b: number) => a + Math.random() * (b - a);
    const pickHue = () => { const r = Math.random(); return r < 0.5 ? rnd(28, 42) : r < 0.8 ? rnd(196, 210) : rnd(352, 360); };

    const makeStreak = (spread: boolean): Streak => {
      const z = Math.random() ** 1.4;
      return {
        x: spread ? rnd(0, w) : w + rnd(0, w * 0.4),
        y: h * (calm ? 0.52 : 0.58) + z * h * 0.34,
        len: (0.12 + z * 0.5) * w * 0.35,
        v: (0.35 + z * 1.5) * w * (calm ? 0.05 : 0.09),
        th: 0.8 + z * 3.2,
        hue: pickHue(),
        a: 0.25 + z * 0.55,
      };
    };
    const makeBokeh = (): Bokeh => ({
      x: rnd(0, w), y: h * rnd(0.36, 0.62), r: rnd(6, 26), v: rnd(4, 14), hue: pickHue(), a: rnd(0.08, 0.32),
    });

    const resize = () => {
      const r = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = Math.max(1, r.width); h = Math.max(1, r.height);
      canvas.width = w * dpr; canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const n = Math.round(Math.min(46, Math.max(14, w / 30)) * (calm ? 0.6 : 1));
      streaks = Array.from({ length: n }, () => makeStreak(true));
      bokeh = Array.from({ length: Math.round(n * 0.7) }, makeBokeh);
      draw(0);
    };

    function draw(dt: number) {
      ctx!.clearRect(0, 0, w, h);
      ctx!.globalCompositeOperation = light ? "source-over" : "lighter";
      const L = light ? 46 : 78, K = light ? 0.6 : 1;
      for (const b of bokeh) {
        b.x -= b.v * dt;
        if (b.x < -b.r * 2) { b.x = w + b.r * 2; b.y = h * rnd(0.36, 0.62); }
        const g = ctx!.createRadialGradient(b.x, b.y, 0, b.x, b.y, b.r);
        g.addColorStop(0, `hsla(${b.hue},95%,${light ? 58 : 68}%,${b.a * K})`);
        g.addColorStop(0.6, `hsla(${b.hue},95%,60%,${b.a * 0.4 * K})`);
        g.addColorStop(1, `hsla(${b.hue},95%,60%,0)`);
        ctx!.fillStyle = g;
        ctx!.beginPath(); ctx!.arc(b.x, b.y, b.r, 0, Math.PI * 2); ctx!.fill();
      }
      for (let i = 0; i < streaks.length; i++) {
        const s = streaks[i];
        s.x -= s.v * dt;
        if (s.x + s.len < 0) streaks[i] = makeStreak(false);
        const g = ctx!.createLinearGradient(s.x, 0, s.x + s.len, 0);
        g.addColorStop(0, `hsla(${s.hue},100%,${L}%,${s.a * K})`);
        g.addColorStop(1, `hsla(${s.hue},100%,60%,0)`);
        ctx!.fillStyle = g;
        ctx!.fillRect(s.x, s.y, s.len, s.th);
      }
      ctx!.globalCompositeOperation = "source-over";
    }

    const tick = (t: number) => {
      const dt = Math.min(0.05, (t - last) / 1000);
      last = t;
      if (visible) draw(dt);
      raf = requestAnimationFrame(tick);
    };

    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    resize();
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; });
    io.observe(canvas);
    if (!reduce) raf = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); io.disconnect(); mo.disconnect(); };
  }, [calm]);

  return <canvas ref={ref} className="scene-trails" aria-hidden="true" />;
}


/* ------------------------------------------------------------------ composed scene */

export function Scene({ variant = "hero", children }: { variant?: "hero" | "full" | "strip"; children?: ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const onMove = (e: PointerEvent<HTMLDivElement>) => {
    const el = root.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--px", String(((e.clientX - r.left) / r.width - 0.5) * 2));
    el.style.setProperty("--py", String(((e.clientY - r.top) / r.height - 0.5) * 2));
  };
  return (
    <div ref={root} className={`scene scene-${variant}`} onPointerMove={onMove} aria-hidden="true">
      <div className="scene-sky" />
      <div className="scene-city" />
      {variant !== "strip" && <div className="scene-road"><i /></div>}
      <Trails calm={variant === "strip"} />
      <div className="scene-vignette" />
      <div className="scene-grain" />
      {children}
    </div>
  );
}
