import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { api, pdfUrl } from "../api";
import { go } from "../App";
import { Icon } from "../icons";
import { Scene } from "../components/Scene";
import type { Doc } from "../types";

export const MODEL_NAMES = [
  "Alcazar", "Creta", "Creta N Line", "Creta Electric", "i20", "i20 N Line", "Aura", "Grand i10 Nios", "Venue",
  "Venue N Line", "Verna", "Exter", "Tucson", "Ioniq 5",
];

const fmtDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const fmtSize = (b: number) => (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

function StatusCell({ d }: { d: Doc }) {
  if (d.status === "ready") return <span className="pill ok"><Icon name="check" size={14} />Ready</span>;
  if (d.status === "failed") return <span className="pill bad"><Icon name="alert" size={14} />Failed</span>;
  return (
    <div className="progress-cell">
      <span className="pill info">{d.status === "queued" ? "Queued" : "Processing"}</span>
      <div className="bar" role="progressbar" aria-valuenow={d.progress} aria-valuemin={0} aria-valuemax={100} aria-label={`${d.title} processing`}>
        <span style={{ width: `${Math.max(d.progress, 4)}%` }} />
      </div>
      <small className="muted">{d.stage}</small>
    </div>
  );
}

function Row({ d, onChange }: { d: Doc; onChange: () => void }) {
  const [editing, setEditing] = useState(false);
  const [model, setModel] = useState(d.model);
  const [confirm, setConfirm] = useState(false);
  const [err, setErr] = useState("");

  const run = async (fn: () => Promise<unknown>) => {
    setErr("");
    try { await fn(); onChange(); } catch (e) { setErr((e as Error).message); }
  };

  return (
    <li className="doc-row">
      <div className="doc-name">
        <span className="doc-icon"><Icon name="file" /></span>
        <div>
          <strong title={d.title}>{d.title}</strong>
          <small className="muted">{d.filename} · {fmtSize(d.size_bytes)}{d.pages ? ` · ${d.pages} pages` : ""}</small>
        </div>
      </div>

      <div className="doc-meta">
      <div className="doc-model" data-label="Model">
        {editing ? (
          <form onSubmit={(e) => { e.preventDefault(); run(async () => { await api.patchDoc(d.id, { model }); setEditing(false); }); }}>
            <input list="model-names" value={model} onChange={(e) => setModel(e.target.value)} aria-label="Vehicle model" autoFocus
              onKeyDown={(e) => e.key === "Escape" && setEditing(false)} />
            <button className="btn sm primary" type="submit">Save</button>
          </form>
        ) : (
          <button className="model-chip" onClick={() => { setModel(d.model); setEditing(true); }} aria-label={`Vehicle model: ${d.model || "not set"}. Edit`}>
            {d.model || <span className="muted">Set model</span>}<Icon name="edit" size={14} />
          </button>
        )}
      </div>

      <div className="doc-date" data-label="Uploaded">{fmtDate(d.uploaded_at)}</div>
      <div className="doc-status" data-label="Status"><StatusCell d={d} /></div>
      </div>

      <div className="doc-actions">
        {d.status === "ready" && (
          <a className="btn sm ghost" href={pdfUrl(d.id)} target="_blank" rel="noopener noreferrer"><Icon name="external" size={16} />View</a>
        )}
        {(d.status === "failed" || d.status === "ready") && (
          <button className="btn sm ghost" onClick={() => run(() => api.reprocess(d.id))} title="Re-read and re-index this PDF"><Icon name="retry" size={16} />Reprocess</button>
        )}
        {confirm ? (
          <span className="confirm">
            <button className="btn sm danger" onClick={() => run(() => api.deleteDoc(d.id))}>Delete</button>
            <button className="btn sm ghost" onClick={() => setConfirm(false)}>Keep</button>
          </span>
        ) : (
          <button className="btn sm ghost" onClick={() => setConfirm(true)} aria-label={`Delete ${d.title}`}><Icon name="trash" size={16} /></button>
        )}
      </div>
      {d.status === "failed" && d.error && <p className="row-note bad" role="alert"><Icon name="alert" size={16} />{d.error}</p>}
      {err && <p className="row-note bad" role="alert"><Icon name="alert" size={16} />{err}</p>}
    </li>
  );
}

export function Library() {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [loadErr, setLoadErr] = useState("");
  const [model, setModel] = useState("");
  const [drag, setDrag] = useState(false);
  const [uploading, setUploading] = useState<string[]>([]);
  const [errors, setErrors] = useState<{ name: string; msg: string }[]>([]);
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try { setDocs(await api.documents()); setLoadErr(""); } catch (e) { setLoadErr((e as Error).message); }
  }, []);

  useEffect(() => { load(); }, [load]);
  const busy = docs?.some((d) => d.status === "queued" || d.status === "processing");
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(load, 1500);
    return () => clearInterval(t);
  }, [busy, load]);

  async function upload(files: FileList | File[]) {
    const list = Array.from(files);
    setErrors([]);
    for (const f of list) {
      setUploading((u) => [...u, f.name]);
      try { await api.upload(f, model); } catch (e) { setErrors((x) => [...x, { name: f.name, msg: (e as Error).message }]); }
      setUploading((u) => u.filter((n) => n !== f.name));
      await load();
    }
  }

  const onDrop = (e: DragEvent) => { e.preventDefault(); setDrag(false); if (e.dataTransfer.files.length) upload(e.dataTransfer.files); };
  const readyDocs = docs?.filter((d) => d.status === "ready") ?? [];
  const ready = readyDocs.length;
  const pages = readyDocs.reduce((n, d) => n + d.pages, 0);
  const passages = readyDocs.reduce((n, d) => n + d.chunk_count, 0);

  return (
    <div className="page">
      <datalist id="model-names">{MODEL_NAMES.map((m) => <option key={m} value={m} />)}</datalist>
      <header className="page-head">
        <Scene variant="strip" />
        <div className="page-head-copy">
          <h1 className="reveal">Library</h1>
          <p className="reveal" style={{ ["--d" as string]: "100ms" }}>Brochures are read, split into searchable passages and indexed as soon as they upload.</p>
          {ready > 0 && (
            <button className="btn primary lg reveal" style={{ ["--d" as string]: "200ms" }} onClick={() => go("/chat")}>
              <Icon name="chat" size={18} />Ask a question
            </button>
          )}
        </div>
        <dl className="stats reveal" style={{ ["--d" as string]: "160ms" }}>
          <div><dt>Brochures ready</dt><dd>{ready}</dd></div>
          <div><dt>Pages read</dt><dd>{pages.toLocaleString()}</dd></div>
          <div><dt>Passages indexed</dt><dd>{passages.toLocaleString()}</dd></div>
        </dl>
      </header>

      <section
        className={`drop ${drag ? "over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={onDrop}
        aria-label="Upload brochures"
      >
        <span className="drop-icon"><Icon name="upload" size={22} /></span>
        <div className="drop-copy">
          <strong>Drop Hyundai brochure PDFs here</strong>
          <small className="muted">Text-based PDFs up to 25 MB. Scanned image-only files can&rsquo;t be read.</small>
        </div>
        <div className="drop-controls">
          <label className="inline-field">
            <span>Vehicle model</span>
            <input list="model-names" placeholder="Auto-detect" value={model} onChange={(e) => setModel(e.target.value)} />
          </label>
          <button className="btn primary" onClick={() => fileRef.current?.click()}><Icon name="plus" size={18} />Choose files</button>
          <input ref={fileRef} type="file" accept="application/pdf,.pdf" multiple hidden
            onChange={(e) => { if (e.target.files?.length) upload(e.target.files); e.target.value = ""; }} />
        </div>
      </section>

      {uploading.length > 0 && <p className="note" role="status"><Icon name="upload" size={16} />Uploading {uploading.join(", ")}…</p>}
      {errors.map((x) => (
        <p key={x.name} className="note bad" role="alert"><Icon name="alert" size={16} /><span><strong>{x.name}:</strong> {x.msg}</span></p>
      ))}

      {loadErr && <p className="note bad" role="alert"><Icon name="alert" size={16} />{loadErr} <button className="link" onClick={load}>Retry</button></p>}

      {docs === null && !loadErr && (
        <ul className="doc-list" aria-busy="true" aria-label="Loading documents">
          {[0, 1, 2].map((i) => <li key={i} className="doc-row skeleton-row"><span className="skeleton w60" /><span className="skeleton w30" /></li>)}
        </ul>
      )}

      {docs && docs.length === 0 && (
        <div className="empty">
          <h2>No brochures yet</h2>
          <p>Upload the Alcazar, Creta, i20 and Aura brochures to try comparisons and recommendations. Everything you ask is answered only from these files.</p>
        </div>
      )}

      {docs && docs.length > 0 && (
        <div className="lib-body">
          <div className="doc-head" aria-hidden="true">
            <span>Document</span><span>Model</span><span>Uploaded</span><span>Status</span><span />
          </div>
          <ul className="doc-list" aria-label="Uploaded brochures">
            {docs.map((d) => <Row key={`${d.id}-${d.status}-${d.model}`} d={d} onChange={load} />)}
          </ul>
        </div>
      )}
    </div>
  );
}
