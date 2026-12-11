import { useEffect, useId, useRef, type PointerEvent, type ReactNode } from "react";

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

/* ------------------------------------------------------------------ the car (original vector art) */

const BODY =
  "M96 272 L90 236 Q88 206 108 198 L168 188 C180 160 192 128 222 117 C300 108 460 100 548 104 C600 106 646 148 700 190 " +
  "L836 204 Q872 208 890 232 L902 262 Q904 272 890 272 L777.8 272 A66 66 0 1 0 658.2 272 L321.8 272 A66 66 0 1 0 202.2 272 L96 272 Z";

function Wheel({ cx }: { cx: number }) {
  return (
    <g transform={`translate(${cx} 244)`}>
      <circle r="58" fill="#04060a" />
      <circle r="53" fill="none" stroke="#1d2739" strokeWidth="2" />
      <g className="wheel-spin">
        <circle r="40" fill="url(#rim)" />
        {[0, 60, 120, 180, 240, 300].map((a) => (
          <path key={a} d="M-5 -9 L-7 -38 Q0 -41 7 -38 L5 -9Z" fill="#090e17" transform={`rotate(${a})`} />
        ))}
        <circle r="9" fill="#090e17" stroke="#9db3d4" strokeWidth="1.500" />
      </g>
    </g>
  );
}

export function Car({ className }: { className?: string }) {
  const uid = useId().replace(/:/g, "");
  const id = (s: string) => `${s}-${uid}`;
  return (
    <svg className={className} viewBox="0 0 960 330" aria-hidden="true" focusable="false" overflow="visible">
      <defs>
        <linearGradient id={id("body")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5a7fb4" />
          <stop offset=".16" stopColor="#25395a" />
          <stop offset=".55" stopColor="#0c1424" />
          <stop offset="1" stopColor="#05080f" />
        </linearGradient>
        <linearGradient id={id("sheen")} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#fff" stopOpacity="0" />
          <stop offset=".35" stopColor="#bfe3ff" stopOpacity=".22" />
          <stop offset=".5" stopColor="#fff" stopOpacity=".05" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={id("glass")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1d3556" />
          <stop offset="1" stopColor="#070c16" />
        </linearGradient>
        <radialGradient id="rim" cx=".35" cy=".3" r="1">
          <stop offset="0" stopColor="#c9d6ea" />
          <stop offset=".5" stopColor="#5a6b88" />
          <stop offset="1" stopColor="#1a2233" />
        </radialGradient>
        <linearGradient id={id("beam")} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#ffe2b0" stopOpacity=".75" />
          <stop offset="1" stopColor="#ffb86b" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={id("fade")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity=".5" />
          <stop offset=".6" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <mask id={id("mask")} maskUnits="userSpaceOnUse" x="-100" y="300" width="1200" height="300">
          <rect x="-100" y="300" width="1200" height="300" fill={`url(#${id("fade")})`} />
        </mask>
        <clipPath id={id("clip")}><path d={BODY} /></clipPath>
        <filter id={id("glow")} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="5" /></filter>
      </defs>

      {/* wet-road reflection */}
      <g mask={`url(#${id("mask")})`} opacity=".55">
        <g transform="translate(0 604) scale(1 -1)">
          <path d={BODY} fill="#16233b" />
          <Wheel cx={262} /><Wheel cx={718} />
        </g>
      </g>

      <ellipse cx="500" cy="303" rx="440" ry="9" fill="#000" opacity=".7" />

      {/* beam */}
      <path className="beam" d="M890 226 L1500 120 L1500 330 Z" fill={`url(#${id("beam")})`} />

      <g className="car-bob">
        <path d={BODY} fill={`url(#${id("body")})`} />
        <g clipPath={`url(#${id("clip")})`}>
          <rect x="60" y="100" width="900" height="190" fill={`url(#${id("sheen")})`} className="sheen" />
          <path d="M110 222 C300 208 620 208 880 228" stroke="#8fb8ee" strokeOpacity=".22" strokeWidth="2" fill="none" />
          <path d="M84 270 L910 270" stroke="#000" strokeOpacity=".72" strokeWidth="44" />
        </g>
        
        {/* glass */}
        <path d="M184 188 C194 156 204 132 232 123 C300 115 340 114 394 114 L394 188Z" fill={`url(#${id("glass")})`} />
        <path d="M408 114 C460 113 520 113 548 115 C594 117 628 150 664 188 L408 188Z" fill={`url(#${id("glass")})`} />
        <path d="M252 128 L336 120 L296 188 L214 188Z" fill="#fff" opacity=".06" />
        <path d="M232 106 C320 97 470 95 548 99" fill="none" stroke="#a9c0e0" strokeOpacity=".55" strokeWidth="3" strokeLinecap="round" />
        {/* arches, cladding, details */}
        <path d="M202.200 272 A66 66 0 1 1 321.800 272" transform="translate(0 0)" fill="none" stroke="#05080f" strokeWidth="6" />
        <path d="M658.200 272 A66 66 0 1 1 777.800 272" fill="none" stroke="#05080f" strokeWidth="6" />
        <path d="M400 112 L400 236 M566 196 L566 236" stroke="#05080f" strokeOpacity=".7" strokeWidth="2" />
        <rect x="364" y="206" width="22" height="4" rx="2" fill="#a3bbdc" opacity=".65" />
        <path d="M668 188 l32 6 -4 12 -32 -5z" fill="#0a111e" />
        {/* lamps */}
        <path d="M90 214 L108 208 L110 226 L92 232Z" fill="#ff4d4d" />
        <path d="M90 214 L108 208 L110 226 L92 232Z" fill="#ff2a2a" filter={`url(#${id("glow")})`} opacity=".9" />
        <path d="M850 210 L890 226 L882 236 L846 220Z" fill="#fff7e2" />
        <path d="M850 210 L890 226 L882 236 L846 220Z" fill="#ffd28a" filter={`url(#${id("glow")})`} className="lamp" />
        <path d="M884 250 L900 250" stroke="#ffd28a" strokeWidth="3" strokeLinecap="round" opacity=".8" />
        
        <Wheel cx={262} /><Wheel cx={718} />
      </g>
    </svg>
  );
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
      {variant !== "strip" && <div className="scene-car"><Car /></div>}
      <div className="scene-vignette" />
      <div className="scene-grain" />
      {children}
    </div>
  );
}
