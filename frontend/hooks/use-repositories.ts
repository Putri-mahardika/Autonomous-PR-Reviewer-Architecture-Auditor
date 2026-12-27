"use client";

import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "@/lib/api-client";
import type { Repository, RepositoryListResponse } from "@/types/repository";

/** Hook untuk mengambil daftar repository terhubung serta menambahkan/menghapus repo. */
export function useRepositories() {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<RepositoryListResponse>("/repositories");
      setRepositories(res.data);
      setTotal(res.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repositories");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const connectRepository = useCallback(
    async (fullName: string) => {
      await apiRequest<Repository>("/repositories", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName }),
      });
      await refresh();
    },
    [refresh]
  );

  const removeRepository = useCallback(
    async (repositoryId: string) => {
      await apiRequest<void>(`/repositories/${repositoryId}`, {
        method: "DELETE",
      });
      await refresh();
    },
    [refresh]
  );

  return {
    repositories,
    total,
    loading,
    error,
    refresh,
    connectRepository,
    removeRepository,
  };
}
