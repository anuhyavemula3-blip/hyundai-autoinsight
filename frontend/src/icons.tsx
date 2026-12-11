import { useId, type ReactNode, type SVGProps } from "react";

// One drawn icon set: 20px grid, 1.75 stroke, round caps. Paths authored for this app.
const paths: Record<string, ReactNode> = {
  spark: <><path d="M10 3v4M10 13v4M3 10h4M13 10h4" /><path d="m5.500 5.500 2 2M12.500 12.500l2 2M14.500 5.500l-2 2M7.500 12.500l-2 2" /></>,
  bolt: <path d="M11 2.500 4.500 11H10l-1 6.500L15.500 9H10z" />,
  shield: <><path d="M10 2.500 4 5v4.500c0 3.700 2.500 6.300 6 8 3.500-1.700 6-4.300 6-8V5z" /><path d="m7.500 10 2 2 3.500-4" /></>,
  seat: <><path d="M6 3.500c1 0 1.500.7 1.500 1.700L8 11h5.500a2 2 0 0 1 2 2V15" /><path d="M5 15.500h11M8 11l-.5 4.500" /></>,
  chip: <><rect x="5.500" y="5.500" width="9" height="9" rx="1.500" /><path d="M8 2.500v3M12 2.500v3M8 14.500v3M12 14.500v3M2.500 8h3M2.500 12h3M14.500 8h3M14.500 12h3" /></>,
  layers: <><path d="m10 3 7 3.500-7 3.500-7-3.500z" /><path d="m3 10 7 3.500 7-3.500M3 13.500 10 17l7-3.500" /></>,
  compare: <><path d="M7 4 3.500 7.500 7 11M13 9l3.500 3.500L13 16" /><path d="M3.500 7.500H12M16.500 12.500H8" /></>,
  chat: <path d="M4 5.5A2.500 2.500 0 0 1 6.500 3h7A2.500 2.500 0 0 1 16 5.500v5a2.500 2.500 0 0 1-2.500 2.500H9l-3.500 3v-3A2.500 2.500 0 0 1 4 10.500z" />,
  library: <><path d="M4 4.500h3.500v11H4z" /><path d="M9 4.500h3.500v11H9z" /><path d="m14.200 5.200 3-.8 2 10.600-3 .8z" transform="translate(-1.500 .5)" /></>,
  upload: <><path d="M10 13V4.500" /><path d="m6.500 7.500 3.500-3.500 3.500 3.500" /><path d="M4 12.500v2A1.500 1.500 0 0 0 5.500 16h9a1.500 1.500 0 0 0 1.500-1.500v-2" /></>,
  file: <><path d="M6 3h5.500L15 6.500V16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" /><path d="M11.500 3v3.500H15" /></>,
  send: <><path d="M10 15.500V5" /><path d="m5.500 9.500 4.500-4.500 4.500 4.500" /></>,
  plus: <><path d="M10 4.500v11" /><path d="M4.500 10h11" /></>,
  trash: <><path d="M4.500 6h11" /><path d="M8 6V4.500h4V6" /><path d="m6 6 .6 9a1 1 0 0 0 1 .9h4.800a1 1 0 0 0 1-.9l.6-9" /></>,
  retry: <><path d="M15.500 10a5.500 5.500 0 1 1-1.600-3.900" /><path d="M15.500 4v3h-3" /></>,
  edit: <><path d="m4 16 .6-3L13 4.600a1.400 1.400 0 0 1 2 0l.4.4a1.400 1.400 0 0 1 0 2L7 15.400z" /><path d="m11.500 6 2.500 2.500" /></>,
  external: <><path d="M8 5H5.500A1.500 1.500 0 0 0 4 6.500v8A1.500 1.500 0 0 0 5.500 16h8a1.500 1.500 0 0 0 1.500-1.500V12" /><path d="M11 4h5v5" /><path d="M16 4 9.500 10.500" /></>,
  check: <path d="m4.500 10.500 3.500 3.500 7.500-8" />,
  alert: <><path d="M10 3.500 17 16H3z" /><path d="M10 8.500v3" /><path d="M10 13.800v.1" /></>,
  info: <><circle cx="10" cy="10" r="6.500" /><path d="M10 9.500v4" /><path d="M10 6.800v.1" /></>,
  x: <><path d="m5.500 5.500 9 9" /><path d="m14.500 5.500-9 9" /></>,
  logout: <><path d="M8 4H5.500A1.500 1.500 0 0 0 4 5.500v9A1.500 1.500 0 0 0 5.500 16H8" /><path d="M12 6.500 15.500 10 12 13.500" /><path d="M15.500 10H8" /></>,
  eye: <><path d="M2.500 10S5 5 10 5s7.500 5 7.500 5-2.500 5-7.500 5-7.500-5-7.500-5z" /><circle cx="10" cy="10" r="2.200" /></>,
  eyeOff: <><path d="M3 3l14 14" /><path d="M8.200 5.200A7 7 0 0 1 10 5c5 0 7.500 5 7.500 5a12 12 0 0 1-2.200 2.800M6 6.400A11.500 11.500 0 0 0 2.500 10S5 15 10 15c1 0 2-.2 2.800-.6" /></>,
  history: <><path d="M3.500 10a6.500 6.500 0 1 0 2-4.700" /><path d="M3.500 4v3.500H7" /><path d="M10 6.500V10l2.500 1.500" /></>,
  search: <><circle cx="9" cy="9" r="4.500" /><path d="m12.500 12.500 3.500 3.500" /></>,
  arrow: <><path d="M4.500 10h11" /><path d="m11 5.500 4.500 4.500-4.500 4.500" /></>,
  chevron: <path d="m7 8 3 3 3-3" />,
  sun: <><circle cx="10" cy="10" r="3.200" /><path d="M10 2.500v1.800M10 15.700v1.800M2.500 10h1.800M15.700 10h1.800M4.700 4.700l1.300 1.300M14 14l1.300 1.300M4.700 15.300 6 14M14 6l1.300-1.300" /></>,
  moon: <path d="M16.200 11.600A6.500 6.500 0 0 1 8.400 3.800a6.500 6.500 0 1 0 7.800 7.800z" />,
};

export type IconName = keyof typeof paths;

export function Icon({ name, size = 20, ...rest }: { name: IconName; size?: number } & Omit<SVGProps<SVGSVGElement>, "name">) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.75}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" {...rest}>
      {paths[name]}
    </svg>
  );
}

/** Mark: two converging road lines forming an A, crossed by a headlight streak. */
export function Logo({ size = 28 }: { size?: number }) {
  const g = useId().replace(/:/g, "");
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="logo">
      <defs>
        <linearGradient id={`lg-${g}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1a3d70" />
          <stop offset="1" stopColor="#060a12" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#lg-${g})`} />
      <rect x=".5" y=".5" width="31" height="31" rx="8.500" fill="none" stroke="#9cc8ff" strokeOpacity=".28" />
      <path d="M8 24 16 8l8 16" fill="none" stroke="#e8f3ff" strokeWidth="2.600" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M11.600 19.400h8.800" stroke="#ffb86b" strokeWidth="2.400" strokeLinecap="round" />
    </svg>
  );
}
