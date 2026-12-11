import { useState } from "react";

import type { Hit } from "../api/types";
import { CodeBlock } from "./CodeBlock";

const PREVIEW_LINES = 25;

export function ResultCard({ hit }: { hit: Hit }) {
  const { chunk } = hit;
  const lines = chunk.text.split("\n");
  const [expanded, setExpanded] = useState(false);
  const truncated = !expanded && lines.length > PREVIEW_LINES;
  const code = truncated ? lines.slice(0, PREVIEW_LINES).join("\n") : chunk.text;

  return (
    <article className="result" aria-label={`${chunk.path}:${chunk.start_line}`}>
      <header className="result-header">
        <span className="path">
          {chunk.path}
          <span className="lines">
            :{chunk.start_line}-{chunk.end_line}
          </span>
        </span>
        <span className={`badge kind-${chunk.kind}`}>{chunk.kind}</span>
        {chunk.symbol && <code className="symbol">{chunk.symbol}</code>}
        <span className="score" title="cosine similarity">
          {hit.score.toFixed(3)}
        </span>
      </header>
      <CodeBlock code={code} language={chunk.language} firstLine={chunk.start_line} />
      {lines.length > PREVIEW_LINES && (
        <button type="button" className="link" onClick={() => setExpanded(!expanded)}>
          {expanded ? "Show less" : `Show all ${lines.length} lines`}
        </button>
      )}
    </article>
  );
}
