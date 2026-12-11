import DOMPurify from "dompurify";
import { marked } from "marked";
import { useMemo } from "react";

marked.setOptions({ gfm: true, breaks: false });

/** Renders assistant Markdown: sanitised, tables scroll inside their own container, [S3] becomes a citation button. */
export function renderMarkdown(md: string): string {
  const raw = marked.parse(md, { async: false }) as string;
  const clean = DOMPurify.sanitize(raw, { USE_PROFILES: { html: true }, FORBID_ATTR: ["style"] });
  return clean
    .replace(/<table>/g, '<div class="table-wrap" tabindex="0" role="region" aria-label="Comparison table"><table>')
    .replace(/<\/table>/g, "</table></div>")
    .replace(/\[S(\d+)\]/g, '<button type="button" class="cite" data-cite="S$1" aria-label="Source $1">$1</button>');
}

export function Markdown({ text, onCite }: { text: string; onCite?: (id: string) => void }) {
  const html = useMemo(() => renderMarkdown(text), [text]);
  return (
    <div
      className="prose"
      dangerouslySetInnerHTML={{ __html: html }}
      onClick={(e) => {
        const el = (e.target as HTMLElement).closest<HTMLElement>("[data-cite]");
        if (el && onCite) onCite(el.dataset.cite!);
      }}
    />
  );
}
