"use client";

import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api-client";
import type { Review, ReviewListResponse, ReviewStatusResponse } from "@/types/review";

const TERMINAL_STATUSES = new Set(["completed", "failed"]);

/** Hook daftar review dengan auto-polling saat masih ada review yang sedang berjalan. */
export function useReviews(pollIntervalMs = 4000) {
  const [reviews, setReviews] = useState<Review[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchReviews = useCallback(async (silent = false) => {
    if (!silent) {
      setLoading(true);
    }
    setError(null);
    try {
      const res = await apiRequest<ReviewListResponse>("/reviews");
      setReviews(res.data);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load reviews");
    } finally {
      if (!silent) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void fetchReviews(false);
  }, [fetchReviews]);

  const hasActiveReview = reviews.some((r) => !TERMINAL_STATUSES.has(r.status));

  useEffect(() => {
    if (!hasActiveReview) {
      return;
    }
    const timer = setInterval(() => {
      void fetchReviews(true);
    }, pollIntervalMs);
    return () => clearInterval(timer);
  }, [hasActiveReview, pollIntervalMs, fetchReviews]);

  return {
    reviews,
    total,
    loading,
    error,
    hasActiveReview,
    refresh: () => fetchReviews(false),
  };
}

/** Hook polling status untuk satu review detail hingga mencapai completed/failed. */
export function useReviewStatusPolling(
  reviewId: string,
  initialStatus?: string,
  pollIntervalMs = 3000
) {
  const [statusData, setStatusData] = useState<ReviewStatusResponse | null>(null);

  const isTerminal =
    TERMINAL_STATUSES.has(statusData?.status ?? initialStatus ?? "");

  useEffect(() => {
    if (!reviewId || isTerminal) {
      return;
    }
    const timer = setInterval(async () => {
      try {
        const res = await apiRequest<ReviewStatusResponse>(
          `/reviews/${reviewId}/status`
        );
        setStatusData(res);
      } catch {
        // Biarkan polling berikutnya mencoba ulang jika jaringan sempat terputus
      }
    }, pollIntervalMs);

    return () => clearInterval(timer);
  }, [reviewId, isTerminal, pollIntervalMs]);

  return statusData;
}
