import type { IndexStatus, Stats } from "../api/types";

interface IndexPanelProps {
  stats: Stats | null;
  status: IndexStatus | null;
  onReindex(): void;
}

function progress(status: IndexStatus): string {
  if (status.state === "running") {
    return `Indexing ${status.processed_files}/${status.total_files} files…`;
  }
  if (status.state === "failed") {
    return `Indexing failed: ${status.error ?? "unknown error"}`;
  }
  if (status.state === "succeeded" && status.report) {
    const r = status.report;
    return `Indexed in ${r.seconds}s: +${r.files_added} ~${r.files_modified} -${r.files_deleted} files, ${r.chunks_embedded} chunks embedded, ${r.chunks_reused} reused`;
  }
  return "";
}

export function IndexPanel({ stats, status, onReindex }: IndexPanelProps) {
  const running = status?.state === "running";
  return (
    <section className="index-panel" aria-label="Index">
      {stats && (
        <p className="stats">
          <strong>{stats.files}</strong> files · <strong>{stats.chunks}</strong> chunks ·{" "}
          {Object.entries(stats.languages)
            .map(([language, count]) => `${language} ${count}`)
            .join(", ") || "no languages yet"}
          <span className="engine">
            {stats.chunker} chunker · {stats.embedder} · {stats.vector_backend}
          </span>
        </p>
      )}
      <button type="button" onClick={onReindex} disabled={running}>
        {running ? "Indexing…" : "Re-index"}
      </button>
      {status && <p className={`status status-${status.state}`}>{progress(status)}</p>}
    </section>
  );
}
