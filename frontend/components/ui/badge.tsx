import { cn } from "@/lib/utils";

type BadgeTone =
  | "neutral"
  | "success"
  | "info"
  | "warning"
  | "danger"
  | "critical";

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-zinc-700 bg-zinc-900 text-zinc-300",
  success: "border-emerald-800 bg-emerald-950/70 text-emerald-300",
  info: "border-sky-800 bg-sky-950/70 text-sky-300",
  warning: "border-amber-800 bg-amber-950/70 text-amber-300",
  danger: "border-red-800 bg-red-950/70 text-red-300",
  critical: "border-rose-700 bg-rose-950 text-rose-200",
};

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: BadgeTone;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
        TONE_CLASSES[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function ReviewStatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  const tone: BadgeTone =
    s === "completed"
      ? "success"
      : s === "failed"
        ? "danger"
        : s === "analyzing" || s === "validating" || s === "publishing"
          ? "info"
          : "warning";

  return <Badge tone={tone}>{s.toUpperCase()}</Badge>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  const s = severity.toLowerCase();
  const tone: BadgeTone =
    s === "critical"
      ? "critical"
      : s === "high"
        ? "danger"
        : s === "medium"
          ? "warning"
          : "neutral";

  return <Badge tone={tone}>{s.toUpperCase()}</Badge>;
}
