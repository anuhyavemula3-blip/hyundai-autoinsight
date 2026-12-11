import { useCallback, useEffect, useState } from "react";
import { api, setUnauthorizedHandler } from "./api";
import { Icon, Logo } from "./icons";
import { ThemeToggle } from "./components/ThemeToggle";
import { Auth } from "./pages/Auth";
import { Chat } from "./pages/Chat";
import { Library } from "./pages/Library";
import type { User } from "./types";

type Route = { page: "chat"; id: number | null } | { page: "library" };

function parseHash(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  if (h.startsWith("library")) return { page: "library" };
  const m = h.match(/^chat\/(\d+)/);
  return { page: "chat", id: m ? Number(m[1]) : null };
}

export const go = (to: string) => { window.location.hash = to; };

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined); // undefined = checking
  const [route, setRoute] = useState<Route>(parseHash);

  useEffect(() => {
    const on = () => setRoute(parseHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  const signOut = useCallback(async () => {
    await api.logout().catch(() => {});
    setUser(null);
    go("/chat");
  }, []);

  if (user === undefined) {
    return <div className="boot" role="status" aria-label="Loading"><Logo size={44} /><span className="boot-bar" /></div>;
  }
  if (user === null) return <Auth onAuthed={setUser} />;

  return (
    <div className="shell">
      <a className="skip" href="#main">Skip to content</a>
      <aside className="rail">
        <a className="brand" href="#/chat" aria-label="AutoInsight home">
          <Logo size={34} />
          <span className="brand-name">Auto<b>Insight</b></span>
        </a>
        <nav aria-label="Primary" className="nav">
          <a href="#/chat" className="nav-link" aria-current={route.page === "chat" ? "page" : undefined}>
            <Icon name="chat" /><span>Assistant</span>
          </a>
          <a href="#/library" className="nav-link" aria-current={route.page === "library" ? "page" : undefined}>
            <Icon name="library" /><span>Library</span>
          </a>
        </nav>
        <div className="rail-foot">
          <div className="who" title={user.email}>
            <span className="avatar" aria-hidden="true">{(user.name || user.email)[0].toUpperCase()}</span>
            <span className="who-text"><strong>{user.name}</strong><small>{user.email}</small></span>
          </div>
          <button className="btn ghost sm signout" onClick={signOut}><Icon name="logout" size={18} /><span>Sign out</span></button>
        </div>
      </aside>
      <main id="main" className="main">
        <header className="topbar">
          <a className="topbar-brand" href="#/chat" aria-label="AutoInsight home"><Logo size={26} /></a>
          <h1 className="topbar-title">{route.page === "library" ? "Library" : "Assistant"}</h1>
          <ThemeToggle />
        </header>
        <div key={route.page} className="view">
          {route.page === "library" ? <Library /> : <Chat conversationId={route.id} />}
        </div>
      </main>
    </div>
  );
}
