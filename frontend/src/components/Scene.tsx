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
/* An Alcazar-inspired three-row SUV: tall upright stance, forest-green body, gloss-black greenhouse with a kinked
   third-row window, silver roof rails and skid plates, full-width LED light bar. Drawn from the official brochure's
   cover (colour, stance, lighting signature); no Hyundai logos or traced artwork. */

const BODY =
  "M100 276 L94 196 C93 150 104 114 140 68 C148 58 160 56 174 56 L640 54 C690 58 722 100 742 152 L850 168 " +
  "Q890 174 898 206 L904 252 Q906 276 890 276 L783 276 A68 68 0 1 0 661 276 L317 276 A68 68 0 1 0 195 276 L100 276 Z";
const CABIN = "M134 152 C142 124 160 96 188 66 L640 62 C684 66 716 104 738 152 Z";
const WX = 256, WY = 244, FX = 722;

function Wheel({ cx }: { cx: number }) {
  return (
    <g transform={`translate(${cx} ${WY})`}>
      <circle r="58" fill="#04060a" />
      <circle r="54" fill="none" stroke="#1d2739" strokeWidth="2" />
      <g className="wheel-spin">
        <circle r="43" fill="url(#rim)" />
        {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
          <path key={a} d="M-4 -12 L-6.500 -41 Q0 -43.500 6.500 -41 L4 -12Z" fill="#0b121d" transform={`rotate(${a})`} />
        ))}
        <circle r="43" fill="none" stroke="#d9e3f2" strokeOpacity=".55" strokeWidth="1.500" />
        <circle r="10" fill="#0b121d" stroke="#aebfd8" strokeWidth="1.500" />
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
          <stop offset="0" stopColor="#5f9b7c" />
          <stop offset=".14" stopColor="#2f6a50" />
          <stop offset=".5" stopColor="#173f2f" />
          <stop offset="1" stopColor="#07150f" />
        </linearGradient>
        <linearGradient id={id("sheen")} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#fff" stopOpacity="0" />
          <stop offset=".35" stopColor="#d6ffe9" stopOpacity=".26" />
          <stop offset=".5" stopColor="#fff" stopOpacity=".05" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={id("glass")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2a4a63" />
          <stop offset="1" stopColor="#070d16" />
        </linearGradient>
        <radialGradient id="rim" cx=".35" cy=".3" r="1">
          <stop offset="0" stopColor="#e3ebf6" />
          <stop offset=".5" stopColor="#7d8da8" />
          <stop offset="1" stopColor="#252f43" />
        </radialGradient>
        <linearGradient id={id("beam")} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#fff0cf" stopOpacity=".8" />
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
        <filter id={id("soft")} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14" /></filter>
      </defs>

      {/* wet-road reflection */}
      <g mask={`url(#${id("mask")})`} opacity=".55">
        <g transform="translate(0 604) scale(1 -1)">
          <path d={BODY} fill="#1b3b2d" />
          <Wheel cx={WX} /><Wheel cx={FX} />
        </g>
      </g>

      <ellipse cx="500" cy="303" rx="450" ry="9" fill="#000" opacity=".7" />

      {/* desert dust kicked up behind the rear wheel */}
      <g className="dust" filter={`url(#${id("soft")})`}>
        <ellipse cx="90" cy="286" rx="64" ry="20" fill="#d9a766" opacity=".55" />
        <ellipse cx="40" cy="270" rx="48" ry="16" fill="#e8bd83" opacity=".4" />
      </g>

      {/* beam */}
      <path className="beam" d="M892 206 L1500 110 L1500 330 Z" fill={`url(#${id("beam")})`} />

      <g className="car-bob">
        <path d={BODY} fill={`url(#${id("body")})`} />
        <g clipPath={`url(#${id("clip")})`}>
          <rect x="60" y="40" width="900" height="250" fill={`url(#${id("sheen")})`} className="sheen" />
          {/* character line + shoulder highlight */}
          <path d="M112 214 C320 196 620 196 884 214" stroke="#bdf2d6" strokeOpacity=".28" strokeWidth="2" fill="none" />
          <path d="M110 234 C320 224 620 224 886 236" stroke="#000" strokeOpacity=".28" strokeWidth="3" fill="none" />
          {/* black lower cladding and silver skid plates */}
          <rect x="60" y="254" width="880" height="30" fill="#05090d" opacity=".82" />
          <path d="M826 258 L912 252 L912 282 L826 282Z" fill="#c4ced9" />
          <path d="M84 258 L170 258 L170 282 L84 282Z" fill="#aab6c4" />
          <path d="M832 266 L906 262" stroke="#6c7a8c" strokeWidth="2" />
        </g>
        {/* gloss-black greenhouse, kinked third-row window */}
        <path d={CABIN} fill="#05090d" />
        <path d="M152 148 C160 122 174 98 194 80 L364 76 L364 148Z" fill={`url(#${id("glass")})`} />
        <path d="M376 76 L536 74 L536 148 L376 148Z" fill={`url(#${id("glass")})`} />
        <path d="M548 74 L626 72 C668 76 698 106 720 148 L548 148Z" fill={`url(#${id("glass")})`} />
        <path d="M206 84 L270 82 L236 148 L168 148Z" fill="#fff" opacity=".07" />
        <path d="M140 152 L736 152" stroke="#d6dfeb" strokeOpacity=".7" strokeWidth="2.500" />
        {/* silver roof rails */}
        <path d="M196 52 L636 50" stroke="#cfd8e4" strokeWidth="5" strokeLinecap="round" />
        <path d="M230 56 L230 52 M360 56 L360 52 M520 56 L520 52 M600 56 L600 52" stroke="#8f9db0" strokeWidth="3" />
        {/* door shut-lines + handles */}
        <path d="M368 154 L368 248 M542 154 L542 248" stroke="#04100b" strokeOpacity=".75" strokeWidth="2" />
        <rect x="326" y="178" width="24" height="4.500" rx="2.200" fill="#cdd8e6" opacity=".75" />
        <rect x="492" y="178" width="24" height="4.500" rx="2.200" fill="#cdd8e6" opacity=".75" />
        <rect x="662" y="176" width="24" height="4.500" rx="2.200" fill="#cdd8e6" opacity=".75" />
        <path d="M728 136 l30 8 -6 14 -30 -6z" fill="#07130d" />
        {/* LED signature: slim cluster + full-width light bar, connected tail bar */}
        <path d="M842 178 L892 190 L890 200 L838 188Z" fill="#fff7e2" />
        <path d="M842 178 L892 190 L890 200 L838 188Z" fill="#ffd28a" filter={`url(#${id("glow")})`} className="lamp" />
        <path d="M770 164 L890 178" stroke="#fffdf5" strokeWidth="2.500" strokeLinecap="round" />
        <path d="M770 164 L890 178" stroke="#ffe6b0" strokeWidth="5" strokeLinecap="round" filter={`url(#${id("glow")})`} className="lamp" opacity=".8" />
        <rect x="868" y="238" width="22" height="8" rx="3" fill="#ffe9b8" opacity=".9" />
        <path d="M94 136 L112 134 L114 214 L100 216Z" fill="#ff4a4a" />
        <path d="M94 136 L112 134 L114 214 L100 216Z" fill="#ff2a2a" filter={`url(#${id("glow")})`} opacity=".9" />
        <Wheel cx={WX} /><Wheel cx={FX} />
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
