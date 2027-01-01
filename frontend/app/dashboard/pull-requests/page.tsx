"use client";

import { InstallGitHubApp, integrationStatus } from "@/components/github-install";
import type { Repository } from "@/types/repository";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { GitPullRequest as PRIcon, Play } from "lucide-react";
import { Badge, ReviewStatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { useRepositories } from "@/hooks/use-repositories";
import { startGitHubLogin } from "@/lib/auth";
import { ApiError, apiRequest } from "@/lib/api-client";
import type { PullRequest, PullRequestListResponse } from "@/types/pull-request";
import type { Review, ReviewCreateResponse, ReviewListResponse } from "@/types/review";

export default function PullRequestsPage() {
  const { repositories, loading: repoLoading } = useRepositories();
  const [selectedRepoId, setSelectedRepoId] = useState<string>("");
  const [synced, setSynced] = useState<Repository | null>(null);
  const selected = synced?.id === selectedRepoId ? synced : repositories.find(r => r.id === selectedRepoId);
  const [syncing, setSyncing] = useState(false);
  const [syncError, setSyncError] = useState<Error | null>(null);
  const request = useRef(0);
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [pullRequests, setPullRequests] = useState<PullRequest[]>([]);
  const [reviewsByPr, setReviewsByPr] = useState<Record<string, Review[]>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [triggeringPrId, setTriggeringPrId] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedRepoId && repositories.length > 0) {
      const id = new URLSearchParams(window.location.search).get("repositoryId");
      setSelectedRepoId(repositories.find(r => r.id === id)?.id ?? repositories[0].id);
    }
  }, [repositories, selectedRepoId]);

  const loadPullRequests = useCallback(async () => {
    if (!selectedRepoId) {
      setPullRequests([]);
      return;
    }
    const sequence = ++request.current;
    setLoading(true);
    setError(null);
    setSyncError(null);
    setSyncing(true);
    const history = async () => {
      const prRes = await apiRequest<PullRequestListResponse>(
        `/repositories/${selectedRepoId}/pull-requests?limit=25&offset=${offset}`
      );
      if (sequence !== request.current) return;
      setTotal(prRes.total);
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
      if (sequence !== request.current) return;
      setReviewsByPr(Object.fromEntries(entries));
      setLoading(false);
    };
    const sync = apiRequest<Repository>(`/repositories/${selectedRepoId}/sync`, { method: "POST" })
      .catch(err => {
        if (sequence === request.current) setSyncError(err);
        return null;
      });
    try {
      await history().catch(err => {
        if (sequence === request.current) setError(err.message);
      });
      const result = await sync;
      if (sequence !== request.current || !result) return;
      setSynced(result);
      setError(null);
      await history();
    } catch (err) {
      if (sequence === request.current) setError(err instanceof Error ? err.message : "Sync failed");
    } finally {
      if (sequence === request.current) { setLoading(false); setSyncing(false); }
    }
  }, [selectedRepoId, offset]);

  useEffect(() => {
    setPullRequests([]);
    setReviewsByPr({});
    void loadPullRequests();
    const onReturn = () => void loadPullRequests();
    window.addEventListener("focus", onReturn);
    return () => {
      // Invalidate in-flight responses when the repository changes.
      request.current += 1;
      window.removeEventListener("focus", onReturn);
    };
  }, [loadPullRequests]);

  // Read webhook updates without polling GitHub or triggering reviews.
  useEffect(() => {
    if (!selectedRepoId || syncing || loading || !pullRequests.length) return;
    let active = true;
    const sequence = request.current;
    const timer = window.setInterval(async () => {
      if (document.hidden) return;
      try {
        const page = await apiRequest<PullRequestListResponse>(
          `/repositories/${selectedRepoId}/pull-requests?limit=25&offset=${offset}`
        );
        if (!active || sequence !== request.current) return;
        const states = new Map(page.data.map(pr => [pr.id, pr.state]));
        setPullRequests(previous => previous.map(pr =>
          states.has(pr.id) ? { ...pr, state: states.get(pr.id)! } : pr
        ));
      } catch {
        // Keep saved history visible during transient outages.
      }
    }, 30000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [selectedRepoId, offset, syncing, loading, pullRequests.length]);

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
            onChange={(e) => { setOffset(0); setSelectedRepoId(e.target.value); }}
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

      {selected && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-800 p-4 text-sm">
          <div role="status" className="space-y-1 text-zinc-300">
            <p>{syncing ? "Checking GitHub access…" : syncError ? "Sync unavailable" : integrationStatus(selected)}</p>
            {!syncing && !syncError && !selected.github_installation_id && <p><InstallGitHubApp /> · Grant access to {selected.full_name}, then return here.</p>}
            {!syncing && selected.is_active && selected.github_installation_id && !syncError && <p className="text-xs text-zinc-400">PR statuses synced. Choose Run Review for an existing PR. New pushes trigger automatic reviews.</p>}
            {syncError && <p>{syncError.message} Saved reviews may be out of date.</p>}
            {syncError instanceof ApiError && ["github_reconnect_required", "github_unauthorized", "github_not_connected"].includes(syncError.code ?? "") && (
              <Button onClick={async () => {
                try { window.location.assign(await startGitHubLogin()); }
                catch { setError("Unable to start GitHub login. Try again."); }
              }}>Reconnect GitHub</Button>
            )}
          </div>
          <Button disabled={syncing} variant="outline" onClick={loadPullRequests}>{syncing ? "Syncing…" : "Refresh & Sync"}</Button>
        </div>
      )}
      {total > 25 && !loading && !error && (
        <div className="flex items-center gap-3 text-sm">
          <Button disabled={!offset} onClick={() => setOffset(offset - 25)}>Previous</Button>
          {offset + 1}–{Math.min(total, offset + 25)} of {total}
          <Button disabled={offset + 25 >= total} onClick={() => setOffset(offset + 25)}>Next</Button>
        </div>
      )}
      {error ? <ErrorBanner message={error} onRetry={loadPullRequests} /> : null}

      {error && !pullRequests.length ? null : repoLoading || (loading && !pullRequests.length) ? (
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
          title={selected?.github_installation_id ? "No pull requests found" : "Waiting for GitHub App access"}
          description={selected?.github_installation_id ? "Open a pull request on GitHub to start a review." : "Select this repository during installation. Existing open PRs will appear after sync."}
        />
      ) : (
        <div className="space-y-4">
          {pullRequests.map((pr) => {
            const prReviews = reviewsByPr[pr.id] ?? [];
            const latest = prReviews.find(review => review.head_sha === pr.head_sha);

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
                      <Badge tone={pr.state === "open" ? "success" : pr.state === "merged" ? "info" : "danger"}>
                        {pr.state.toUpperCase()}
                      </Badge>
                      {latest ? <ReviewStatusBadge status={latest.status} /> : null}
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={!selected?.github_installation_id || !selected.is_active || !!error || triggeringPrId === pr.id}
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
