"use client";

import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { logoutSession } from "@/lib/auth";
import type { User } from "@/types/repository";

export function Header({ user }: { user: User | null }) {
  const router = useRouter();

  const handleLogout = async () => {
    try {
      await logoutSession();
    } finally {
      router.push("/login");
    }
  };

  return (
    <header className="flex h-14 items-center justify-between border-b border-zinc-800 bg-zinc-950/70 px-6">
      <div className="flex items-center gap-2 text-xs text-zinc-400">
        <span className="inline-block h-2 w-2 rounded-full bg-emerald-500" />
        <span>Autonomous PR Reviewer &amp; Architecture Auditor</span>
      </div>

      <div className="flex items-center gap-3">
        {user ? (
          <span className="text-xs font-medium text-zinc-300">
            @{user.github_username}
          </span>
        ) : null}
        <Button variant="ghost" size="sm" onClick={handleLogout}>
          <LogOut className="h-3.5 w-3.5" />
          <span>Logout</span>
        </Button>
      </div>
    </header>
  );
}
