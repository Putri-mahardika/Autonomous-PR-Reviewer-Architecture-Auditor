"use client";

import dynamic from "next/dynamic";
import { Badge, SeverityBadge } from "@/components/ui/badge";
import type { Finding } from "@/types/finding";

const ReactDiffViewer = dynamic(() => import("react-diff-viewer-continued"), {
  ssr: false,
});

/**
 * Menampilkan code diff & bukti temuan menggunakan react-diff-viewer-continued.
 * Menjaga fokus pada bukti kode nyata yang ditemukan pada baris PR.
 */
export function FindingDiffViewer({ finding }: { finding: Finding }) {
  const beforeSnippet = `// ${finding.file_path} (before line ${finding.line_number})\n// Previous code`;
  const afterSnippet = `// ${finding.file_path} (line ${finding.line_number})\n${finding.evidence}`;

  return (
    <div className="space-y-3 rounded-lg border border-zinc-800 bg-zinc-950 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-mono text-xs text-emerald-400">
            {finding.file_path} : line {finding.line_number}
          </p>
          <h4 className="mt-1 text-sm font-semibold text-zinc-100">
            {finding.title}
          </h4>
        </div>
        <div className="flex items-center gap-2">
          <SeverityBadge severity={finding.severity} />
          <Badge tone="neutral">{finding.category}</Badge>
          <Badge tone="info">conf {(finding.confidence * 100).toFixed(0)}%</Badge>
        </div>
      </div>

      <p className="text-xs text-zinc-300">{finding.description}</p>

      <div className="overflow-hidden rounded-md border border-zinc-800 text-xs">
        <ReactDiffViewer
          oldValue={beforeSnippet}
          newValue={afterSnippet}
          splitView={false}
          useDarkTheme
          hideLineNumbers={false}
          leftTitle="Diff Context"
        />
      </div>

      <div className="rounded-md border border-emerald-900/60 bg-emerald-950/30 p-3">
        <p className="text-xs font-semibold text-emerald-300">Recommendation</p>
        <p className="mt-1 text-xs text-zinc-200">{finding.recommendation}</p>
      </div>
    </div>
  );
}
