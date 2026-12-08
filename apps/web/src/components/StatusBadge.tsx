import { Ban, CheckCircle2, CircleDashed, Loader2, XCircle } from "lucide-react";
import type { RunStatus } from "../api";

const META: Record<RunStatus, { label: string; Icon: typeof CheckCircle2 }> = {
  success: { label: "Success", Icon: CheckCircle2 },
  failed: { label: "Failed", Icon: XCircle },
  running: { label: "Running", Icon: Loader2 },
  queued: { label: "Queued", Icon: CircleDashed },
  cancelled: { label: "Cancelled", Icon: Ban },
};

// Status is always icon + text + color, never color alone.
export function StatusBadge({ status }: { status: RunStatus }) {
  const { label, Icon } = META[status];
  return (
    <span className={`badge badge--${status}`}>
      <Icon size={14} aria-hidden="true" className={status === "running" ? "spin" : undefined} />
      {label}
    </span>
  );
}
