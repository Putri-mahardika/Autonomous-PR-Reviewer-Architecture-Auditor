"use client";

import Image from "next/image";
import { InstallApp } from "@/components/install-app";
import { useState } from "react";
import { Github } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/state-views";
import { startGitHubLogin } from "@/lib/auth";

export default function LoginPage() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleGitHubOAuth = async () => {
    setLoading(true);
    setError(null);
    try {
      const authUrl = await startGitHubLogin();
      window.location.href = authUrl;
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to start GitHub OAuth flow"
      );
      setLoading(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-zinc-950 p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <Image src="/pr-192.png" width={80} height={80} alt="" className="mb-5" />
          <CardTitle className="text-xl">Sign in to PR Reviewer</CardTitle>
          <p className="mt-1 text-xs text-zinc-400">
            Authentication is handled securely by the FastAPI backend via GitHub OAuth.
            Tokens are never stored in browser storage.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          {error ? <ErrorBanner message={error} /> : null}
          <Button
            className="w-full"
            onClick={handleGitHubOAuth}
            disabled={loading}
          >
            <Github className="h-4 w-4" />
            <span>{loading ? "Redirecting to GitHub..." : "Continue with GitHub"}</span>
          </Button>
          <InstallApp />
        </CardContent>
      </Card>
    </main>
  );
}
