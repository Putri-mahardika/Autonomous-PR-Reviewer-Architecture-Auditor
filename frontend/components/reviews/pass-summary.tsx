import { CircleCheck } from "lucide-react";
import type { PassSummary } from "@/types/review";

export function ReviewPassed({ summary }: { summary: PassSummary }) {
  const stats = [
    ["Previous findings", summary.previous_findings],
    ["Current findings", summary.current_findings],
    ["Resolved issues", summary.resolved_issues],
  ] as const;

  return (
    <section
      aria-labelledby="pass-title"
      role="status"
      className="overflow-hidden rounded-xl border border-emerald-800/70 bg-gradient-to-br from-emerald-950/50 to-zinc-950"
    >
      <div className="flex items-start gap-3 p-5 sm:p-6">
        <CircleCheck aria-hidden className="mt-0.5 h-6 w-6 shrink-0 text-emerald-400" />
        <div>
          <h2 id="pass-title" className="text-lg font-semibold text-emerald-300">
            AI Review Passed
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-zinc-300">
            All previously detected issues appear resolved in the reviewed changes.
          </p>
        </div>
      </div>
      <dl className="grid divide-y divide-emerald-900/60 border-t border-emerald-900/60 bg-black/20 sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {stats.map(([label, value]) => (
          <div key={label} className="flex items-center justify-between gap-2 px-5 py-3 sm:block sm:p-6">
            <dt className="text-sm text-zinc-300">{label}</dt>
            <dd className={`text-xl font-semibold tabular-nums sm:mt-2 sm:text-3xl ${label === "Resolved issues" ? "text-emerald-300" : "text-zinc-50"}`}>
              {value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
