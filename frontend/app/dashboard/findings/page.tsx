"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Badge, SeverityBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { apiRequest } from "@/lib/api-client";
import type { Finding, FindingListResponse, ResolutionStatus } from "@/types/finding";

export default function FindingsPage() {
  const [findings, setFindings] = useState<Finding[]>([]);
  const [severity, setSeverity] = useState("");
  const [category, setCategory] = useState("");
  const [fileFilter, setFileFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadFindings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (severity) {
        params.set("severity", severity);
      }
      if (category) {
        params.set("category", category);
      }
      if (fileFilter.trim()) {
        params.set("file_path", fileFilter.trim());
      }
      const query = params.toString();
      const res = await apiRequest<FindingListResponse>(
        `/findings${query ? `?${query}` : ""}`
      );
      setFindings(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load findings");
    } finally {
      setLoading(false);
    }
  }, [severity, category, fileFilter]);

  useEffect(() => {
    void loadFindings();
  }, [loadFindings]);

  const handleUpdateResolution = async (
    findingId: string,
    resolutionStatus: ResolutionStatus
  ) => {
    try {
      const updated = await apiRequest<Finding>(`/findings/${findingId}`, {
        method: "PATCH",
        body: JSON.stringify({ resolution_status: resolutionStatus }),
      });
      setFindings((prev) =>
        prev.map((item) => (item.id === findingId ? updated : item))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update finding");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Findings</h1>
        <p className="text-sm text-zinc-400">
          Filter detected bugs, security risks, and architecture issues across Pull Requests.
        </p>
      </div>

      {/* Filter toolbar */}
      <div className="flex flex-wrap gap-3">
        <select
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          aria-label="Filter by severity"
          className="rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100"
        >
          <option value="">All Severities</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>

        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="Filter by category"
          className="rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100"
        >
          <option value="">All Categories</option>
          <option value="bug">Bug</option>
          <option value="security">Security</option>
          <option value="architecture">Architecture</option>
          <option value="quality">Quality</option>
        </select>

        <input
          type="text"
          value={fileFilter}
          onChange={(e) => setFileFilter(e.target.value)}
          placeholder="Filter by file path..."
          aria-label="Filter by file path"
          className="min-w-[220px] flex-1 rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500"
        />
      </div>

      {error ? <ErrorBanner message={error} onRetry={loadFindings} /> : null}

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : findings.length === 0 ? (
        <EmptyState
          title="No matching findings"
          description="Try clearing your filters or run a new Pull Request review."
        />
      ) : (
        <div className="space-y-3">
          {findings.map((finding) => (
            <Card key={finding.id}>
              <CardContent className="space-y-3 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <SeverityBadge severity={finding.severity} />
                      <Badge tone="neutral">{finding.category}</Badge>
                      <Badge
                        tone={
                          finding.resolution_status === "resolved"
                            ? "success"
                            : "warning"
                        }
                      >
                        {finding.resolution_status}
                      </Badge>
                    </div>
                    <Link
                      href={`/dashboard/reviews/${finding.review_id}`}
                      className="mt-2 block text-sm font-semibold text-zinc-100 hover:text-emerald-400"
                    >
                      {finding.title}
                    </Link>
                    <p className="mt-0.5 font-mono text-xs text-zinc-400">
                      {finding.file_path} · Line {finding.line_number}
                    </p>
                  </div>

                  <div className="flex gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        void handleUpdateResolution(finding.id, "resolved")
                      }
                    >
                      Mark Resolved
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() =>
                        void handleUpdateResolution(finding.id, "ignored")
                      }
                    >
                      Ignore
                    </Button>
                  </div>
                </div>

                <p className="text-xs text-zinc-300">{finding.description}</p>
                <pre className="overflow-x-auto rounded bg-zinc-900 p-2.5 text-xs text-zinc-200">
                  {finding.evidence}
                </pre>
                <p className="text-xs text-emerald-300">
                  Recommendation: {finding.recommendation}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
