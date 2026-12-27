"use client";

import Link from "next/link";
import { ReviewStatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { useReviews } from "@/hooks/use-reviews";

export default function ReviewsListPage() {
  const { reviews, loading, error, hasActiveReview, refresh } = useReviews();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Reviews</h1>
          <p className="text-sm text-zinc-400">
            All automated and manual Pull Request review executions.
          </p>
        </div>
        {hasActiveReview ? (
          <span className="rounded-full border border-sky-800 bg-sky-950/60 px-3 py-1 text-xs text-sky-300">
            Polling active reviews...
          </span>
        ) : null}
      </div>

      {error ? <ErrorBanner message={error} onRetry={refresh} /> : null}

      <Card>
        <CardHeader>
          <CardTitle>Review History</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="space-y-3">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          ) : reviews.length === 0 ? (
            <EmptyState
              title="No reviews found"
              description="Reviews will appear here once a Pull Request webhook is received."
            />
          ) : (
            <div className="divide-y divide-zinc-800">
              {reviews.map((review) => (
                <Link
                  key={review.id}
                  href={`/dashboard/reviews/${review.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 hover:bg-zinc-900/40"
                >
                  <div>
                    <p className="text-sm font-medium text-zinc-100">
                      Commit{" "}
                      <code className="rounded bg-zinc-900 px-1.5 py-0.5 text-xs text-emerald-300">
                        {review.head_sha.slice(0, 7)}
                      </code>
                      <span className="ml-2 text-xs text-zinc-400">
                        ({review.trigger_action})
                      </span>
                    </p>
                    <p className="mt-0.5 text-xs text-zinc-400">
                      {new Date(review.created_at).toLocaleString()}
                      {review.model_name ? ` · Model: ${review.model_name}` : ""}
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
