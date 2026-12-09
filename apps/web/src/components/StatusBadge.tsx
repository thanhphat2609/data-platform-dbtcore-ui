import { Ban, CheckCircle2, CircleDashed, CircleSlash, Clock3, Loader2, XCircle } from "lucide-react";
import type { RunStatus, TaskStatus } from "../api";

export const STATUS_META: Record<RunStatus | TaskStatus, { label: string; Icon: typeof CheckCircle2 }> = {
  success: { label: "Success", Icon: CheckCircle2 },
  failed: { label: "Failed", Icon: XCircle },
  running: { label: "Running", Icon: Loader2 },
  queued: { label: "Queued", Icon: CircleDashed },
  cancelled: { label: "Cancelled", Icon: Ban },
  pending: { label: "Pending", Icon: Clock3 },
  upstream_failed: { label: "Upstream failed", Icon: CircleSlash },
};

// Status is always icon + text + color, never color alone.
export function StatusBadge({ status }: { status: RunStatus | TaskStatus }) {
  const { label, Icon } = STATUS_META[status];
  return (
    <span className={`badge badge--${status}`}>
      <Icon size={14} aria-hidden="true" className={status === "running" ? "spin" : undefined} />
      {label}
    </span>
  );
}
