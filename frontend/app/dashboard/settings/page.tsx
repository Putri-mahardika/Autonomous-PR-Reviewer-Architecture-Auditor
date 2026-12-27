"use client";

import { useCallback, useEffect, useState } from "react";
import { Github, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorBanner, Skeleton } from "@/components/ui/state-views";
import { apiRequest } from "@/lib/api-client";
import type { GitHubStatus } from "@/types/repository";

export default function SettingsPage() {
  const [ghStatus, setGhStatus] = useState<GitHubStatus | null>(null);
  const [patInput, setPatInput] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiRequest<GitHubStatus>("/github/status");
      setGhStatus(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load GitHub status"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  const handleConnectToken = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!patInput.trim()) {
      return;
    }
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      // Token dikirim ke backend lalu dienkripsi; tidak pernah disimpan di browser
      const res = await apiRequest<GitHubStatus>("/github/connect", {
        method: "POST",
        body: JSON.stringify({ access_token: patInput.trim() }),
      });
      setGhStatus(res);
      setPatInput("");
      setMessage("GitHub token verified and stored securely on the backend.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to connect GitHub token"
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDisconnect = async () => {
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const res = await apiRequest<GitHubStatus>("/github/disconnect", {
        method: "DELETE",
      });
      setGhStatus(res);
      setMessage("GitHub token removed from backend.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to disconnect GitHub"
      );
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Settings &amp; Integrations
        </h1>
        <p className="text-sm text-zinc-400">
          Manage your backend-encrypted GitHub integration and review preferences.
        </p>
      </div>

      {error ? <ErrorBanner message={error} onRetry={loadStatus} /> : null}
      {message ? (
        <div className="rounded-md border border-emerald-800 bg-emerald-950/50 px-4 py-2.5 text-xs text-emerald-300">
          {message}
        </div>
      ) : null}

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div className="flex items-center gap-2">
            <Github className="h-5 w-5 text-zinc-200" />
            <CardTitle>GitHub Connection</CardTitle>
          </div>
          {ghStatus ? (
            <Badge tone={ghStatus.connected ? "success" : "warning"}>
              {ghStatus.connected ? "Connected" : "Not Connected"}
            </Badge>
          ) : null}
        </CardHeader>
        <CardContent className="space-y-4">
          {loading ? (
            <Skeleton className="h-16 w-full" />
          ) : (
            <>
              <p className="text-xs text-zinc-400">
                Account:{" "}
                <span className="font-medium text-zinc-200">
                  @{ghStatus?.github_username ?? "unknown"}
                </span>{" "}
                · Token encrypted at rest in PostgreSQL · GitHub App:{" "}
                <span className="font-medium text-zinc-200">
                  {ghStatus?.github_app_configured ? "Configured" : "Not configured (OAuth/PAT fallback)"}
                </span>
              </p>

              {ghStatus?.github_app_install_url ? (
                <div>
                  <a
                    href={ghStatus.github_app_install_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-2 rounded-md border border-emerald-700 bg-emerald-950/60 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-900/60"
                  >
                    <Github className="h-3.5 w-3.5" />
                    <span>Install / Configure GitHub App on Repositories</span>
                  </a>
                </div>
              ) : null}

              <form
                onSubmit={handleConnectToken}
                className="flex flex-col gap-3 sm:flex-row"
              >
                <input
                  type="password"
                  value={patInput}
                  onChange={(e) => setPatInput(e.target.value)}
                  placeholder="Paste GitHub Personal Access Token (optional update)"
                  aria-label="GitHub access token"
                  className="flex-1 rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-emerald-500 focus:outline-none"
                />
                <Button type="submit" disabled={saving || !patInput.trim()}>
                  Save Token
                </Button>
                {ghStatus?.connected ? (
                  <Button
                    type="button"
                    variant="danger"
                    disabled={saving}
                    onClick={handleDisconnect}
                  >
                    Disconnect
                  </Button>
                ) : null}
              </form>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-emerald-400" />
          <CardTitle>Security &amp; MVP Pipeline</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs text-zinc-400">
          <p>• Webhook Triggers: pull_request (opened + synchronize)</p>
          <p>• Supported Languages: JavaScript &amp; TypeScript</p>
          <p>
            • LLM keys and GitHub tokens are never exposed to the browser or
            stored in localStorage.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
