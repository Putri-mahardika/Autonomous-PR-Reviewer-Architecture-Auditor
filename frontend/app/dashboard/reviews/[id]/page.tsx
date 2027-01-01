"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { ReviewPassed } from "@/components/reviews/pass-summary";
import { FindingDiffViewer } from "@/components/reviews/finding-diff-viewer";
import { Badge, ReviewStatusBadge, SeverityBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { useReviewStatusPolling } from "@/hooks/use-reviews";
import { apiRequest } from "@/lib/api-client";
import type { Finding, FindingListResponse } from "@/types/finding";
import type { Review } from "@/types/review";

export default function ReviewDetailPage() {
  const params = useParams<{ id: string }>();
  const reviewId = params.id;

  const [review, setReview] = useState<Review | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDetail = useCallback(async () => {
    if (!reviewId) {
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [rev, fRes] = await Promise.all([
        apiRequest<Review>(`/reviews/${reviewId}`),
        apiRequest<FindingListResponse>(`/reviews/${reviewId}/findings`),
      ]);
      setReview(rev);
      setFindings(fRes.data);
      if (fRes.data.length > 0) {
        setSelectedFindingId((prev) => prev ?? fRes.data[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load review details");
    } finally {
      setLoading(false);
    }
  }, [reviewId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const polledStatus = useReviewStatusPolling(reviewId, review?.status);

  // Jika polling mendeteksi transisi ke completed/failed, muat ulang findings terbaru
  useEffect(() => {
    if (
      polledStatus &&
      review &&
      polledStatus.status !== review.status &&
      (polledStatus.status === "completed" || polledStatus.status === "failed")
    ) {
      void loadDetail();
    }
  }, [polledStatus, review, loadDetail]);

  const effectiveStatus = polledStatus?.status ?? review?.status ?? "received";
  const selectedFinding =
    findings.find((f) => f.id === selectedFindingId) ?? findings[0] ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            href="/dashboard"
            className="inline-flex items-center gap-1 rounded-md border border-zinc-800 px-2.5 py-1.5 text-xs text-zinc-300 hover:bg-zinc-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>Back</span>
          </Link>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Review Detail</h1>
            {review ? (
              <p className="text-xs text-zinc-400">
                Commit <code>{review.head_sha.slice(0, 7)}</code> · Trigger:{" "}
                {review.trigger_action}
                {review.model_name ? ` · Model: ${review.model_name}` : ""}
              </p>
            ) : null}
          </div>
        </div>

        {review ? <ReviewStatusBadge status={effectiveStatus} /> : null}
      </div>

      {error ? <ErrorBanner message={error} onRetry={loadDetail} /> : null}

      {review?.status === "failed" && review.error_message ? (
        <ErrorBanner
          message={`Review failed: ${review.error_message}`}
          onRetry={loadDetail}
        />
      ) : null}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-28 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : error || effectiveStatus === "failed" ? null : review?.id === reviewId &&
        review.status === "completed" && review.pass_summary && findings.length === 0 ? (
        <ReviewPassed summary={review.pass_summary} />
      ) : findings.length === 0 ? (
        <EmptyState
          title={
            review?.status === "completed"
              ? "No issues detected"
              : "Analysis in progress"
          }
          description={
            review?.status === "completed"
              ? "All checked files passed static analysis and AI review with no validated findings."
              : `Current stage: ${effectiveStatus.toUpperCase()}. This page polls automatically.`
          }
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Daftar temuan di sebelah kiri */}
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle>Findings ({findings.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {findings.map((finding) => {
                const isSelected = selectedFinding?.id === finding.id;
                const publishedComment = finding.review_comments.find(
                  (c) => c.published_status === "published"
                );

                return (
                  <button
                    key={finding.id}
                    type="button"
                    onClick={() => setSelectedFindingId(finding.id)}
                    className={`w-full rounded-md border p-3 text-left transition-colors ${
                      isSelected
                        ? "border-emerald-600 bg-zinc-900"
                        : "border-zinc-800 bg-zinc-950 hover:border-zinc-700"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <SeverityBadge severity={finding.severity} />
                      <div className="flex items-center gap-1.5">
                        <Badge tone="neutral">{finding.category}</Badge>
                        {publishedComment ? (
                          <Badge tone="success">Published</Badge>
                        ) : null}
                      </div>
                    </div>
                    <p className="mt-2 text-sm font-medium text-zinc-100">
                      {finding.title}
                    </p>
                    <p className="mt-1 font-mono text-xs text-zinc-400">
                      {finding.file_path} · Line {finding.line_number}
                    </p>
                  </button>
                );
              })}
            </CardContent>
          </Card>

          {/* Code diff viewer + detail rekomendasi di sebelah kanan */}
          <div className="lg:col-span-7">
            {selectedFinding ? (
              <FindingDiffViewer finding={selectedFinding} />
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
