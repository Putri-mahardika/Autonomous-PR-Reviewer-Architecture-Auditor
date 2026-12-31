import Image from "next/image";
import { InstallApp } from "@/components/install-app";
import Link from "next/link";

/** Halaman landing awal dengan navigasi ke Dashboard atau Login GitHub OAuth. */
export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-8 text-center">
      <Image src="/pr-192.png" width={80} height={80} alt="" className="mb-5" />
      <h1 className="text-3xl font-semibold tracking-tight">
        Autonomous PR Reviewer &amp; Architecture Auditor
      </h1>
      <p className="mt-3 max-w-xl text-sm text-zinc-400">
        Automated GitHub Pull Request analysis with repository context, static checks,
        structured AI findings, and inline PR comments.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <Link
          href="/dashboard"
          className="rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500"
        >
          Open Dashboard
        </Link>
        <Link
          href="/login"
          className="rounded-md border border-zinc-700 px-4 py-2 text-sm font-medium text-zinc-200 hover:bg-zinc-900"
        >
          Sign in with GitHub
        </Link>
      </div>
      <div className="mt-4"><InstallApp /></div>
    </main>
  );
}
