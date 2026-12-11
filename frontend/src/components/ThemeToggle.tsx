import { useSyncExternalStore } from "react";
import { Icon } from "../icons";

export type Theme = "light" | "dark";
const KEY = "autoinsight-theme";
const listeners = new Set<() => void>();

const read = (): Theme => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");
const subscribe = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };

export function setTheme(t: Theme) {
  const root = document.documentElement;
  const apply = () => { root.dataset.theme = t; listeners.forEach((l) => l()); };
  try { localStorage.setItem(KEY, t); } catch { /* storage may be blocked; theme still applies for this visit */ }
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const vt = (document as Document & { startViewTransition?: (cb: () => void) => unknown }).startViewTransition;
  if (vt && !reduce) vt.call(document, apply);
  else {
    root.classList.add("theme-anim");
    apply();
    setTimeout(() => root.classList.remove("theme-anim"), 600);
  }
}

export function ThemeToggle() {
  const theme = useSyncExternalStore(subscribe, read);
  const dark = theme === "dark";
  return (
    <button type="button" className="theme-toggle" role="switch" aria-checked={dark} aria-label="Dark mode"
      title={dark ? "Switch to light mode" : "Switch to dark mode"} onClick={() => setTheme(dark ? "light" : "dark")}>
      <span className="knob"><Icon name="sun" size={16} className="i-sun" /><Icon name="moon" size={16} className="i-moon" /></span>
    </button>
  );
}
