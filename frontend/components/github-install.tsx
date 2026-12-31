"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api-client";
import type { GitHubStatus, Repository } from "@/types/repository";

export function InstallGitHubApp() {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    apiRequest<GitHubStatus>("/github/status")
      .then(status => setUrl(status.github_app_install_url || undefined))
      .catch(() => setUrl(undefined));
  }, []);
  return url ? (
    <a className="font-medium text-emerald-300 underline underline-offset-4"
      href={url} target="_blank" rel="noopener noreferrer">Install GitHub App ↗</a>
  ) : <span>Check GitHub App access in Settings.</span>;
}

export function integrationStatus(repo: Repository) {
  if (!repo.is_active) return "Monitoring paused";
  if (!repo.github_installation_id) return "App access required";
  return repo.webhook_configured
    ? "App installed · PR webhook received"
    : "App installed · Awaiting PR webhook";
}
