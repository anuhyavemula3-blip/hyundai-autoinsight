import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from "react";
import { api, pdfUrl } from "../api";
import { go } from "../App";
import { Icon } from "../icons";
import { Markdown } from "../components/Markdown";
import { FLEET, TOPICS, topicQuestion } from "../components/fleet";
import type { ChatStatus, Conversation, LibrarySummary, Message, Source, TraceStep } from "../types";

function starters(lib: LibrarySummary | null): string[] {
  const names = lib?.models.map((m) => m.model) ?? [];
  const has = (n: string) => names.includes(n);
  const out: string[] = [];
  if (has("Alcazar")) out.push("List the key features of the Hyundai Alcazar");
  if (has("Alcazar") && has("Creta")) out.push("Compare the Alcazar and Creta on engine, safety, comfort and technology");
  if (has("Alcazar")) out.push("What are the differences between the Alcazar variants?");
  if (has("i20") && has("Aura")) out.push("Should I choose the i20 or the Aura for city driving with a small family?");
  const rest = names.filter((n) => n !== "Unlabelled");
  if (out.length < 4 && rest[0]) out.push(`List the key features of the ${rest[0]}`);
  if (out.length < 4 && rest[0]) out.push(`Which ${rest[0]} variants have a sunroof?`);
  if (out.length < 4 && rest.length > 1) out.push(`Compare the ${rest[0]} and ${rest[1]} on safety and technology`);
  return out.slice(0, 4);
}

function relTime(iso: string) {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "Just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

const providerName = (p?: string) => (p === "gemini" ? "Gemini" : p === "claude" ? "Claude" : "a language model");

function describeStep(t: TraceStep): string {
  switch (t.step) {
    case "plan":
      return `Read the question as: ${t.intent}${t.models?.length ? ` · ${t.models.join(", ")}` : ""}${t.aspects?.length ? ` · ${t.aspects.join(", ")}` : ""}${t.carried_context ? " (vehicle taken from your previous question)" : ""}`;
    case "retrieve":
      return `Searched ${t.model ? `the ${t.model} brochure` : "all brochures"} for “${t.query}” and found ${t.found} passage${t.found === 1 ? "" : "s"}`;
    case "model": return `Answered by ${providerName(t.provider)}${t.model ? ` (${t.model})` : ""}, using only passages retrieved from your brochures`;
    case "list_library": return "Checked which brochures are in your library";
    case "fallback": return t.reason ?? "Used the built-in answer engine";
    case "library": return "Looked for processed brochures; there are none yet";
    default: return t.step;
  }
}

const SUPPORT = {
  full: { cls: "ok", icon: "check", text: "Backed by your brochures" },
  partial: { cls: "warn", icon: "info", text: "Partly covered by your brochures" },
  none: { cls: "bad", icon: "alert", text: "Not found in your brochures" },
} as const;

function SourceList({ sources, open, onToggle, flash }: { sources: Source[]; open: boolean; onToggle: (o: boolean) => void; flash: string | null }) {
  return (
    <details className="disclose" open={open} onToggle={(e) => onToggle((e.target as HTMLDetailsElement).open)}>
      <summary><Icon name="file" size={16} />Sources ({sources.length})<Icon name="chevron" size={16} className="chev" /></summary>
      <ol className="sources">
        {sources.map((s) => (
          <li key={s.id} id={`src-${s.id}-${s.doc_id}-${s.page}`} data-src={s.id} className={flash === s.id ? "flash" : ""}>
            <div className="src-head">
              <span className="cite static">{s.id.slice(1)}</span>
              <strong>{s.model || s.doc_title}</strong>
              <span className="muted">p.{s.page}{s.section ? ` · ${s.section}` : ""}</span>
              <a className="src-open" href={pdfUrl(s.doc_id, s.page)} target="_blank" rel="noopener noreferrer">
                Open page {s.page}<Icon name="external" size={14} />
              </a>
            </div>
            <p className="src-snippet">{s.snippet}</p>
          </li>
        ))}
      </ol>
    </details>
  );
}

function Assistant({ m }: { m: Message }) {
  const [open, setOpen] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const sup = m.support ? SUPPORT[m.support] : null;

  const onCite = (id: string) => {
    setOpen(true);
    setFlash(id);
    requestAnimationFrame(() => ref.current?.querySelector(`[data-src="${id}"]`)?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
    setTimeout(() => setFlash(null), 1600);
  };

  return (
    <article className="msg assistant" ref={ref} aria-label="Assistant answer">
      <header className="msg-head"><span className="orb" aria-hidden="true" />AutoInsight</header>
      <Markdown text={m.content} onCite={onCite} />
      <footer className="msg-foot">
        {sup && <span className={`pill ${sup.cls}`}><Icon name={sup.icon} size={14} />{sup.text}</span>}
        <span className="pill plain" title={m.mode === "llm" ? "A language model wrote this from retrieved brochure passages only" : "Assembled directly from retrieved brochure text, with no language model"}>
          {m.mode === "llm" ? `${providerName(m.trace.find((t) => t.step === "model")?.provider)} + brochure retrieval` : "Assembled from brochure text"}
        </span>
      </footer>
      {m.sources.length > 0 && <SourceList sources={m.sources} open={open} onToggle={setOpen} flash={flash} />}
      {m.trace.length > 0 && (
        <details className="disclose">
          <summary><Icon name="search" size={16} />How this was answered<Icon name="chevron" size={16} className="chev" /></summary>
          <ul className="trace">{m.trace.map((t, i) => <li key={i}>{describeStep(t)}</li>)}</ul>
        </details>
      )}
    </article>
  );
}

export function Chat({ conversationId }: { conversationId: number | null }) {
  const [convs, setConvs] = useState<Conversation[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [lib, setLib] = useState<LibrarySummary | null>(null);
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const threadRef = useRef<HTMLDivElement>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);
  const skipLoad = useRef<number | null>(null);

  const refreshConvs = useCallback(() => api.conversations().then(setConvs).catch(() => {}), []);

  useEffect(() => {
    refreshConvs();
    api.library().then(setLib).catch(() => {});
    api.status().then(setStatus).catch(() => {});
  }, [refreshConvs]);

  useEffect(() => {
    setError("");
    if (conversationId === null) { setMessages([]); return; }
    if (skipLoad.current === conversationId) { skipLoad.current = null; return; }
    api.conversation(conversationId).then((c) => setMessages(c.messages)).catch((e) => { setError(e.message); setMessages([]); });
  }, [conversationId]);

  useEffect(() => {
    threadRef.current?.scrollTo({ top: threadRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, pending]);

  useEffect(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = `${Math.min(ta.scrollHeight, 180)}px`;
  }, [input]);

  async function send(text: string) {
    const q = text.trim();
    if (!q || pending) return;
    setError("");
    setInput("");
    setPending(q);
    try {
      let id = conversationId;
      if (id === null) {
        const c = await api.createConversation();
        id = c.id;
        skipLoad.current = id;
        go(`/chat/${id}`);
      }
      const optimistic: Message = { id: -1, role: "user", content: q, sources: [], trace: [], support: "", mode: "", created_at: new Date().toISOString() };
      setMessages((m) => [...m, optimistic]);
      const res = await api.ask(id, q);
      setMessages((m) => [...m.filter((x) => x.id !== -1), res.user_message, res.assistant_message]);
      refreshConvs();
    } catch (e) {
      setMessages((m) => m.filter((x) => x.id !== -1));
      setInput(q);
      setError((e as Error).message);
    } finally {
      setPending(null);
    }
  }

  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(input); }
  };

  async function removeConv(id: number) {
    await api.deleteConversation(id).catch(() => {});
    if (id === conversationId) go("/chat");
    refreshConvs();
  }

  const [picked, setPicked] = useState<string[]>([]);
  const togglePick = (m: string) => setPicked((p) => (p.includes(m) ? p.filter((x) => x !== m) : p.length >= 2 ? [p[1], m] : [...p, m]));
  const fleet = (lib?.models ?? []).map((m) => m.model).filter((m) => m !== "Unlabelled");
  const empty = messages.length === 0 && !pending;
  const noDocs = lib !== null && lib.ready_documents === 0;
  const prompts = starters(lib);

  return (
    <div className="chat">
      <aside className={`history ${showHistory ? "open" : ""}`} aria-label="Conversations">
        <div className="history-head">
          <h2>Conversations</h2>
          <button className="btn sm ghost" onClick={() => { go("/chat"); setShowHistory(false); }}><Icon name="plus" size={16} />New</button>
        </div>
        {convs.length === 0 ? <p className="muted pad">Your questions will be saved here.</p> : (
          <ul>
            {convs.map((c) => (
              <li key={c.id} className={c.id === conversationId ? "active" : ""}>
                <a href={`#/chat/${c.id}`} onClick={() => setShowHistory(false)} aria-current={c.id === conversationId ? "page" : undefined}>
                  <span className="t">{c.title}</span><small>{relTime(c.updated_at)}</small>
                </a>
                <button className="icon-btn" onClick={() => removeConv(c.id)} aria-label={`Delete conversation ${c.title}`}><Icon name="trash" size={16} /></button>
              </li>
            ))}
          </ul>
        )}
      </aside>

      <section className="thread-wrap">
        <div className="chat-bar">
          <button className="btn sm ghost history-toggle" aria-expanded={showHistory} onClick={() => setShowHistory((s) => !s)}>
            <Icon name="history" size={16} />History
          </button>
          {lib && (
            <ul className="avail" aria-label="Brochures available">
              {lib.models.filter((m) => m.model !== "Unlabelled").map((m) => (
                <li key={m.model} title={`${m.documents} brochure${m.documents === 1 ? "" : "s"}, ${m.passages} passages indexed`}><i aria-hidden="true" />{m.model}</li>
              ))}
              {lib.ready_documents === 0 && <li className="none">No brochures yet</li>}
            </ul>
          )}
          {status && (
            <span className="engine" title={`Embeddings: ${status.embedder}`}>
              {status.provider === "gemini" ? `Gemini${status.model ? ` · ${status.model}` : ""}` : status.provider === "claude" ? "Claude" : "Brochure-text engine"}
            </span>
          )}
        </div>

        <div className="thread" ref={threadRef} role="log" aria-live="polite" aria-label="Conversation">
          {empty && (
            <div className="welcome">
              <section className="hero">
                <div className="hero-copy">
                  <h1 className="reveal">{noDocs ? <>Add a brochure to <em>get started</em></> : <>What would you like to <em>know</em>?</>}</h1>
                  <p className="reveal" style={{ ["--d" as string]: "120ms" }}>
                    {noDocs
                      ? "The assistant answers only from brochures you upload, so there is nothing to search yet."
                      : "Pick a model, or two to compare, then choose a topic or type your own question."}
                  </p>
                  {noDocs && (
                    <button className="btn primary lg reveal" style={{ ["--d" as string]: "240ms" }} onClick={() => go("/library")}>
                      <Icon name="upload" size={18} />Upload brochures
                    </button>
                  )}
                </div>
              </section>
              {!noDocs && fleet.length > 0 && (
                <>
                  <ul className="fleet" aria-label="Vehicles in your library">
                    {fleet.map((m, i) => {
                      const v = FLEET[m];
                      const on = picked.includes(m);
                      return (
                        <li key={m} className="reveal" style={{ ["--d" as string]: `${160 + i * 60}ms` }}>
                          <button type="button" className={`vcard ${on ? "on" : ""}`} aria-pressed={on} onClick={() => togglePick(m)}
                            title={v ? `Photo: ${v.credit}` : undefined}>
                            {v ? <img src={v.img} alt={`Hyundai ${m}`} loading="lazy" decoding="async" onError={(e) => { const t = e.currentTarget; if (v.fallback && !t.src.endsWith(v.fallback)) t.src = v.fallback; }} /> : <span className="vph" aria-hidden="true" />}
                            <span className="vmeta">
                              <b>{m}</b>
                              <small>{v?.blurb ?? "Brochure"}</small>
                            </span>
                            <span className="vtick" aria-hidden="true"><Icon name="check" size={14} /></span>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                  <div className="shortcuts" role="group" aria-label="Topic shortcuts">
                    {picked.length === 2 && (
                      <button type="button" className="chip go-compare" onClick={() => send(`Compare the ${picked[0]} and ${picked[1]} in a table on engine, safety, comfort and technology`)}>
                        <Icon name="compare" size={16} />Compare {picked[0]} vs {picked[1]}
                      </button>
                    )}
                    {TOPICS.filter((t) => t.key !== "variants" || picked.length !== 2).map((t) => (
                      <button type="button" key={t.key} className="chip" onClick={() => send(topicQuestion(t.key, picked, fleet))}>
                        <Icon name={t.icon} size={16} />{t.label}
                      </button>
                    ))}
                    {picked.length > 0 && <button type="button" className="chip quiet" onClick={() => setPicked([])}>Clear</button>}
                  </div>
                  <details className="credits">
                    <summary>Photo credits</summary>
                    <ul>
                      {fleet.filter((m) => FLEET[m]).map((m) => <li key={m}>{m}: {FLEET[m].credit}</li>)}
                    </ul>
                  </details>
                </>
              )}
              {!noDocs && prompts.length > 0 && (
                <div className="starters" role="group" aria-label="Suggested questions">
                  {prompts.map((p, i) => (
                    <button key={p} className="starter reveal" style={{ ["--d" as string]: `${320 + i * 70}ms` }} onClick={() => send(p)}>
                      <span className="n">0{i + 1}</span>
                      <span className="q">{p}</span>
                      <Icon name="arrow" size={18} className="go" />
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {messages.map((m, i) =>
            m.role === "user" ? (
              <div key={`${m.id}-${i}`} className="msg user"><p>{m.content}</p></div>
            ) : (
              <Assistant key={`${m.id}-${i}`} m={m} />
            ),
          )}

          {pending && (
            <article className="msg assistant thinking" aria-busy="true" aria-label="Searching brochures">
              <header className="msg-head"><span className="orb live" aria-hidden="true" />Searching your brochures<span className="dots" aria-hidden="true"><i /><i /><i /></span></header>
              <span className="scan" aria-hidden="true" />
              <span className="skeleton w90" /><span className="skeleton w70" /><span className="skeleton w50" />
            </article>
          )}
        </div>

        <form className="composer" onSubmit={(e) => { e.preventDefault(); send(input); }}>
          {error && <p className="note bad" role="alert"><Icon name="alert" size={16} />{error}</p>}
          <div className="composer-box">
            <textarea ref={taRef} rows={1} value={input} maxLength={2000} onChange={(e) => setInput(e.target.value)} onKeyDown={onKey}
              placeholder={noDocs ? "Upload a brochure first" : "Ask about a model, a variant, or a comparison"} aria-label="Your question" disabled={noDocs} />
            <button className="btn primary send" type="submit" disabled={!input.trim() || !!pending || noDocs} aria-label="Send question">
              <Icon name="send" size={18} />
            </button>
          </div>
          <small className="muted foot">Enter to send, Shift+Enter for a new line. Answers come only from your uploaded brochures.</small>
        </form>
      </section>
    </div>
  );
}
