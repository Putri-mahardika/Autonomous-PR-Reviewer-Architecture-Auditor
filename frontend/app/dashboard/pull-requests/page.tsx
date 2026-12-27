"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { GitPullRequest as PRIcon, Play } from "lucide-react";
import { Badge, ReviewStatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { useRepositories } from "@/hooks/use-repositories";
import { apiRequest } from "@/lib/api-client";
import type { PullRequest, PullRequestListResponse } from "@/types/pull-request";
import type { Review, ReviewCreateResponse, ReviewListResponse } from "@/types/review";

export default function PullRequestsPage() {
  const { repositories, loading: repoLoading } = useRepositories();
  const [selectedRepoId, setSelectedRepoId] = useState<string>("");
  const [pullRequests, setPullRequests] = useState<PullRequest[]>([]);
  const [reviewsByPr, setReviewsByPr] = useState<Record<string, Review[]>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [triggeringPrId, setTriggeringPrId] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRepoId && repositories.length > 0) {
      setSelectedRepoId(repositories[0].id);
    }
  }, [repositories, selectedRepoId]);

  const loadPullRequests = useCallback(async () => {
    if (!selectedRepoId) {
      setPullRequests([]);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const prRes = await apiRequest<PullRequestListResponse>(
        `/repositories/${selectedRepoId}/pull-requests`
      );
      setPullRequests(prRes.data);

      // Ambil riwayat review per PR secara paralel
      const entries = await Promise.all(
        prRes.data.map(async (pr) => {
          const revRes = await apiRequest<ReviewListResponse>(
            `/pull-requests/${pr.id}/reviews`
          );
          return [pr.id, revRes.data] as const;
        })
      );
      setReviewsByPr(Object.fromEntries(entries));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load pull requests");
    } finally {
      setLoading(false);
    }
  }, [selectedRepoId]);

  useEffect(() => {
    void loadPullRequests();
  }, [loadPullRequests]);

  const handleManualReview = async (prId: string) => {
    setTriggeringPrId(prId);
    try {
      await apiRequest<ReviewCreateResponse>("/reviews", {
        method: "POST",
        body: JSON.stringify({ pull_request_id: prId }),
      });
      await loadPullRequests();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to trigger manual review");
    } finally {
      setTriggeringPrId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Pull Requests</h1>
          <p className="text-sm text-zinc-400">
            Inspect Pull Requests and per-commit AI review history.
          </p>
        </div>

        {repositories.length > 0 ? (
          <select
            value={selectedRepoId}
            onChange={(e) => setSelectedRepoId(e.target.value)}
            aria-label="Filter by repository"
            className="rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-emerald-500 focus:outline-none"
          >
            {repositories.map((repo) => (
              <option key={repo.id} value={repo.id}>
                {repo.full_name}
              </option>
            ))}
          </select>
        ) : null}
      </div>

      {error ? <ErrorBanner message={error} onRetry={loadPullRequests} /> : null}

      {repoLoading || loading ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-24 w-full" />
        </div>
      ) : repositories.length === 0 ? (
        <EmptyState
          title="No repositories connected"
          description="Connect a repository first to see its Pull Requests."
          action={
            <Link
              href="/dashboard/repositories"
              className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
            >
              Go to Repositories
            </Link>
          }
        />
      ) : pullRequests.length === 0 ? (
        <EmptyState
          title="No Pull Requests tracked yet"
          description="Open or synchronize a Pull Request on GitHub for this repository to start automated reviews."
        />
      ) : (
        <div className="space-y-4">
          {pullRequests.map((pr) => {
            const prReviews = reviewsByPr[pr.id] ?? [];
            const latest = prReviews[0];

            return (
              <Card key={pr.id}>
                <CardContent className="space-y-3 p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <PRIcon className="mt-0.5 h-5 w-5 text-emerald-400" />
                      <div>
                        <p className="text-sm font-semibold text-zinc-100">
                          #{pr.github_pr_number} — {pr.title}
                        </p>
                        <p className="mt-0.5 text-xs text-zinc-400">
                          by @{pr.author} · {pr.head_branch} → {pr.base_branch} · Commit{" "}
                          <code className="text-emerald-300">{pr.head_sha.slice(0, 7)}</code>
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <Badge tone={pr.state === "open" ? "success" : "neutral"}>
                        {pr.state.toUpperCase()}
                      </Badge>
                      {latest ? <ReviewStatusBadge status={latest.status} /> : null}
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={triggeringPrId === pr.id}
                        onClick={() => void handleManualReview(pr.id)}
                      >
                        <Play className="h-3.5 w-3.5" />
                        <span>
                          {triggeringPrId === pr.id ? "Queueing..." : "Run Review"}
                        </span>
                      </Button>
                    </div>
                  </div>

                  {prReviews.length > 0 ? (
                    <div className="border-t border-zinc-800 pt-3">
                      <p className="mb-2 text-xs font-medium text-zinc-400">
                        Review History ({prReviews.length})
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {prReviews.map((rev) => (
                          <Link
                            key={rev.id}
                            href={`/dashboard/reviews/${rev.id}`}
                            className="inline-flex items-center gap-2 rounded-md border border-zinc-800 bg-zinc-900/70 px-2.5 py-1 text-xs hover:border-emerald-600"
                          >
                            <span className="font-mono text-zinc-300">
                              {rev.head_sha.slice(0, 7)}
                            </span>
                            <ReviewStatusBadge status={rev.status} />
                          </Link>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
