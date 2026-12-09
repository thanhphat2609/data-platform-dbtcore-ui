import { AlertTriangle, CheckCircle2, CircleDashed, CircleSlash, XCircle } from "lucide-react";
import type { LineageNode } from "../api";

/** How a dbt node status looks: the tone picks the color, always shown with an icon and a word. */
export function resultTone(status: string | null | undefined): "success" | "failed" | "warned" | "skipped" | "none" {
  if (!status) return "none";
  if (status === "success" || status === "pass") return "success";
  if (status === "warn") return "warned";
  if (status === "skipped") return "skipped";
  return "failed"; // error, fail, runtime error
}

const ICON = {
  success: CheckCircle2,
  failed: XCircle,
  warned: AlertTriangle,
  skipped: CircleSlash,
  none: CircleDashed,
};

export function ResultBadge({ status }: { status: string | null | undefined }) {
  const tone = resultTone(status);
  const Icon = ICON[tone];
  const label = status ? status[0].toUpperCase() + status.slice(1) : "Not run";
  return (
    <span className={`badge badge--${tone}`}>
      <Icon size={14} aria-hidden="true" />
      {label}
    </span>
  );
}

/** A node's edge color: its own result, turned to failed or warned when one of its tests did. */
export function nodeTone(n: LineageNode): string | undefined {
  const own = n.last ? resultTone(n.last.status) : undefined;
  if (own === "failed" || n.tests.failed > 0) return "failed";
  if (own === "warned" || n.tests.warned > 0) return "warned";
  return own;
}
