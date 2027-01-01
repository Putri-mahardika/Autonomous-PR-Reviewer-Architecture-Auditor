"use client";
import { ApiError } from "@/lib/api-client";
import { startGitHubLogin } from "@/lib/auth";

import { InstallGitHubApp, integrationStatus } from "@/components/github-install";
import Link from "next/link";
import { useState } from "react";
import { FolderGit2, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { useRepositories } from "@/hooks/use-repositories";

export default function RepositoriesPage() {
  const {
    repositories,
    loading,
    error,
    refresh,
    connectRepository,
    removeRepository,
  } = useRepositories();

  const [fullName, setFullName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [reconnect, setReconnect] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const handleConnect = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fullName.trim()) {
      return;
    }
    setSubmitting(true);
    setFormError(null);
    setReconnect(false);
    try {
      await connectRepository(fullName.trim());
      setFullName("");
    } catch (err) {
      setReconnect(err instanceof ApiError && ["github_reconnect_required", "github_not_connected"].includes(err.code ?? ""));
      setFormError(
        err instanceof Error ? err.message : "Failed to connect repository"
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Repositories</h1>
        <p className="text-sm text-zinc-400">
          Connect GitHub repositories to monitor Pull Requests automatically.
        </p>
      </div>

      {/* Form tambah repository */}
      <Card>
        <CardHeader>
          <CardTitle>Connect Repository</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="mb-4 space-y-1 text-sm text-zinc-300">
            <p><InstallGitHubApp /> · Select this repository, then connect it here as an owner or admin.</p>
            <p className="text-xs text-zinc-400">Existing open PRs are imported without posting comments. New PRs and pushes trigger reviews that may send code to the AI provider.</p>
          </div>
          <form onSubmit={handleConnect} className="flex flex-col gap-3 sm:flex-row">
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="owner/repository (e.g. developer01/payment-api)"
              aria-label="Repository full name"
              className="flex-1 rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-emerald-500 focus:outline-none"
            />
            <Button type="submit" disabled={submitting || !fullName.trim()}>
              <Plus className="h-4 w-4" />
              <span>{submitting ? "Connecting..." : "Connect"}</span>
            </Button>
          </form>
          {reconnect && <Button onClick={async () => {
            try { window.location.assign(await startGitHubLogin()); }
            catch { setFormError("Unable to start GitHub login. Try again."); }
          }}>Reconnect GitHub</Button>}
          {formError ? (
            <p className="mt-2 text-xs text-red-400">{formError}</p>
          ) : null}
        </CardContent>
      </Card>

      {error ? <ErrorBanner message={error} onRetry={refresh} /> : null}

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-20 w-full" />
        </div>
      ) : repositories.length === 0 ? (
        <EmptyState
          title="No connected repositories"
          description="Add a GitHub repository in owner/repo format above to start monitoring Pull Requests."
        />
      ) : (
        <div className="space-y-3">
          {repositories.map((repo) => (
            <Card key={repo.id}>
              <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
                <div className="flex items-center gap-3">
                  <FolderGit2 className="h-5 w-5 text-emerald-400" />
                  <div>
                    <Link
                      href={`/dashboard/pull-requests?repositoryId=${repo.id}`}
                      className="text-sm font-semibold text-zinc-100 hover:text-emerald-400"
                    >
                      {repo.full_name}
                    </Link>
                    <p className="mt-0.5 text-xs text-zinc-400">
                      Branch: {repo.default_branch} ·{" "}
                      {repo.private ? "Private" : "Public"}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={repo.is_active && repo.github_installation_id ? "success" : "neutral"}>
                    {integrationStatus(repo)}
                  </Badge>
                  <Link className="text-xs text-emerald-300" href={`/dashboard/pull-requests?repositoryId=${repo.id}`}>Sync PRs</Link>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void removeRepository(repo.id)}
                    aria-label={`Disconnect ${repo.full_name}`}
                  >
                    <Trash2 className="h-4 w-4 text-zinc-400 hover:text-red-400" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
