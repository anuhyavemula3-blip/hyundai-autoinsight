import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Icon, Logo } from "../icons";
import { Scene } from "../components/Scene";
import { ThemeToggle } from "../components/ThemeToggle";
import type { User } from "../types";

export function Auth({ onAuthed }: { onAuthed: (u: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const u = mode === "login" ? await api.login(email, password) : await api.register(email, password, name);
      onAuthed(u);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const isLogin = mode === "login";
  return (
    <div className="auth">
      <Scene variant="full" />
      <ThemeToggle />

      <section className="auth-brand" aria-label="About">
        <div className="brand reveal" style={{ ["--d" as string]: "0ms" }}>
          <Logo size={36} />
          <span className="brand-name">Hyundai Auto<b>Insight</b></span>
        </div>

        <div className="auth-pitch">
          <h1 className="reveal" style={{ ["--d" as string]: "120ms" }}>
            Answers from the <em>brochure</em>, not from memory.
          </h1>
          <p className="reveal" style={{ ["--d" as string]: "240ms" }}>
            Upload Hyundai brochures, then ask about features, variants and trade-offs. Every answer cites the page it
            came from, and says so plainly when the brochures don&rsquo;t cover something.
          </p>
          <ul className="readout reveal" style={{ ["--d" as string]: "360ms" }}>
            <li><span>01</span>Spec comparisons as tables</li>
            <li><span>02</span>Variant-by-variant differences</li>
            <li><span>03</span>Recommendations from a customer&rsquo;s needs</li>
          </ul>
        </div>

        <p className="auth-fine">Independent tool. Not affiliated with or endorsed by Hyundai Motor.</p>
      </section>

      <section className="auth-panel reveal" style={{ ["--d" as string]: "200ms" }}>
        <form className="auth-form" onSubmit={submit} noValidate>
          <h2>{isLogin ? "Sign in" : "Create your account"}</h2>
          <p className="muted">{isLogin ? "Welcome back. Your library and chats are waiting." : "Your brochures and chats stay private to your account."}</p>

          {!isLogin && (
            <div className="field">
              <label htmlFor="name">Name <span className="opt">(optional)</span></label>
              <input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} />
            </div>
          )}
          <div className="field">
            <label htmlFor="email">Email</label>
            <input id="email" type="email" inputMode="email" autoComplete="email" required value={email}
              onChange={(e) => setEmail(e.target.value)} aria-invalid={!!error} />
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <div className="input-affix">
              <input id="password" type={show ? "text" : "password"} autoComplete={isLogin ? "current-password" : "new-password"}
                required value={password} onChange={(e) => setPassword(e.target.value)} aria-invalid={!!error}
                aria-describedby={isLogin ? undefined : "pw-hint"} />
              <button type="button" className="affix" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"}>
                <Icon name={show ? "eyeOff" : "eye"} size={18} />
              </button>
            </div>
            {!isLogin && <small id="pw-hint" className="hint">At least 8 characters, with a letter and a number.</small>}
          </div>

          {error && <p className="form-error" role="alert"><Icon name="alert" size={18} />{error}</p>}

          <button className="btn primary block lg" type="submit" disabled={busy || !email || !password}>
            {busy ? "One moment…" : isLogin ? "Sign in" : "Create account"}
            {!busy && <Icon name="arrow" size={18} />}
          </button>

          <p className="switch">
            {isLogin ? "New here?" : "Already have an account?"}{" "}
            <button type="button" className="link" onClick={() => { setMode(isLogin ? "register" : "login"); setError(""); }}>
              {isLogin ? "Create an account" : "Sign in"}
            </button>
          </p>
        </form>
      </section>
    </div>
  );
}
