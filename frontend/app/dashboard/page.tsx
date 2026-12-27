"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ReviewStatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { useRepositories } from "@/hooks/use-repositories";
import { useReviews } from "@/hooks/use-reviews";
import { apiRequest } from "@/lib/api-client";
import type { FindingListResponse } from "@/types/finding";

export default function DashboardOverviewPage() {
  const { total: repoCount, loading: repoLoading } = useRepositories();
  const {
    reviews,
    total: reviewCount,
    loading: reviewLoading,
    error: reviewError,
    hasActiveReview,
    refresh: refreshReviews,
  } = useReviews();

  const [highSeverityCount, setHighSeverityCount] = useState<number>(0);

  useEffect(() => {
    let cancelled = false;
    async function loadHighSeverity() {
      try {
        const [highRes, critRes] = await Promise.all([
          apiRequest<FindingListResponse>("/findings?severity=high&limit=1"),
          apiRequest<FindingListResponse>("/findings?severity=critical&limit=1"),
        ]);
        if (!cancelled) {
          setHighSeverityCount(highRes.total + critRes.total);
        }
      } catch {
        // Biarkan 0 jika gagal memuat ringkasan findings
      }
    }
    void loadHighSeverity();
    return () => {
      cancelled = true;
    };
  }, []);

  const inProgressCount = reviews.filter(
    (r) => r.status !== "completed" && r.status !== "failed"
  ).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Overview</h1>
          <p className="text-sm text-zinc-400">
            Monitor connected repositories, Pull Request reviews, and critical findings.
          </p>
        </div>
        {hasActiveReview ? (
          <span className="rounded-full border border-sky-800 bg-sky-950/60 px-3 py-1 text-xs text-sky-300">
            Live polling active...
          </span>
        ) : null}
      </div>

      {/* Kartu metrik ringkasan */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-1">
            <p className="text-xs text-zinc-400">Repositories</p>
          </CardHeader>
          <CardContent>
            {repoLoading ? (
              <Skeleton className="h-8 w-16" />
            ) : (
              <p className="text-3xl font-bold">{repoCount}</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <p className="text-xs text-zinc-400">Total Reviews</p>
          </CardHeader>
          <CardContent>
            {reviewLoading ? (
              <Skeleton className="h-8 w-16" />
            ) : (
              <p className="text-3xl font-bold">{reviewCount}</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <p className="text-xs text-zinc-400">Critical / High Findings</p>
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold text-red-400">{highSeverityCount}</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-1">
            <p className="text-xs text-zinc-400">In Progress</p>
          </CardHeader>
          <CardContent>
            <p className="text-3xl font-bold text-sky-400">{inProgressCount}</p>
          </CardContent>
        </Card>
      </div>

      {reviewError ? (
        <ErrorBanner message={reviewError} onRetry={refreshReviews} />
      ) : null}

      {/* Daftar aktivitas review terbaru */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Recent Reviews</CardTitle>
          <Link
            href="/dashboard/reviews"
            className="text-xs text-emerald-400 hover:underline"
          >
            View all
          </Link>
        </CardHeader>
        <CardContent>
          {reviewLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          ) : reviews.length === 0 ? (
            <EmptyState
              title="No Pull Request reviews yet"
              description="Connect a GitHub repository and open a Pull Request to trigger an automated AI review."
              action={
                <Link
                  href="/dashboard/repositories"
                  className="rounded-md bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-500"
                >
                  Connect Repository
                </Link>
              }
            />
          ) : (
            <div className="divide-y divide-zinc-800">
              {reviews.slice(0, 8).map((review) => (
                <Link
                  key={review.id}
                  href={`/dashboard/reviews/${review.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 transition-colors hover:bg-zinc-900/40"
                >
                  <div>
                    <p className="text-sm font-medium text-zinc-100">
                      Review · Commit{" "}
                      <code className="rounded bg-zinc-900 px-1.5 py-0.5 text-xs text-emerald-300">
                        {review.head_sha.slice(0, 7)}
                      </code>
                    </p>
                    <p className="mt-0.5 text-xs text-zinc-400">
                      Trigger: {review.trigger_action} ·{" "}
                      {new Date(review.created_at).toLocaleString()}
                    </p>
                  </div>
                  <ReviewStatusBadge status={review.status} />
                </Link>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
