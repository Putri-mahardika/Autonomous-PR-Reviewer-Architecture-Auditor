"use client";

import { InstallApp } from "@/components/install-app";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  FolderGit2,
  GitPullRequest,
  LayoutDashboard,
  Settings,
  ShieldAlert,
} from "lucide-react";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/dashboard/repositories", label: "Repositories", icon: FolderGit2 },
  { href: "/dashboard/pull-requests", label: "Pull Requests", icon: GitPullRequest },
  { href: "/dashboard/findings", label: "Findings", icon: ShieldAlert },
  { href: "/dashboard/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-zinc-800 bg-zinc-950 md:w-60 md:border-b-0 md:border-r">
      <div className="flex h-14 items-center gap-2.5 border-b border-zinc-800 px-5">
        <Image
          src="/pr-192.png"
          alt="PR Reviewer"
          width={28}
          height={28}
          className="h-7 w-7 rounded-md border border-zinc-700/70 object-cover"
        />
        <Link href="/dashboard" className="text-sm font-semibold tracking-tight text-zinc-100">
          PR Reviewer
        </Link>
      </div>

      <nav className="flex flex-row gap-1 overflow-x-auto p-3 md:flex-col">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive =
            item.href === "/dashboard"
              ? pathname === "/dashboard"
              : pathname.startsWith(item.href);

          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-2.5 whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-zinc-900 text-emerald-400"
                  : "text-zinc-400 hover:bg-zinc-900/60 hover:text-zinc-100"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="px-4 pb-3 md:mt-auto"><InstallApp /></div>
    </aside>
  );
}
