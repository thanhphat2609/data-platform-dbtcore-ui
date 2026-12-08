import { CheckCircle2, CircleDashed, Clock, GitBranch, LayoutList, Loader2, Network, Play, Settings, XCircle } from "lucide-react";

type Status = "success" | "failed" | "running" | "queued";

const RUNS: { id: string; job: string; status: Status; trigger: string; branch: string; duration: string }[] = [
  { id: "r-4821", job: "daily-build", status: "running", trigger: "Schedule 06:00", branch: "main", duration: "2m 14s" },
  { id: "r-4820", job: "pr-ci · #112", status: "success", trigger: "GitHub PR", branch: "feat/orders-v2", duration: "4m 02s" },
  { id: "r-4819", job: "daily-build", status: "failed", trigger: "Schedule 06:00", branch: "main", duration: "1m 48s" },
  { id: "r-4818", job: "hourly-marts", status: "success", trigger: "API token", branch: "main", duration: "0m 52s" },
  { id: "r-4817", job: "full-refresh", status: "queued", trigger: "Manual · phat", branch: "main", duration: "—" },
];

const STATUS_META: Record<Status, { label: string; Icon: typeof CheckCircle2 }> = {
  success: { label: "Success", Icon: CheckCircle2 },
  failed: { label: "Failed", Icon: XCircle },
  running: { label: "Running", Icon: Loader2 },
  queued: { label: "Queued", Icon: CircleDashed },
};

function StatusBadge({ status }: { status: Status }) {
  const { label, Icon } = STATUS_META[status];
  return (
    <span className={`badge badge--${status}`}>
      <Icon size={14} aria-hidden="true" className={status === "running" ? "spin" : undefined} />
      {label}
    </span>
  );
}

export default function App() {
  return (
    <div className="shell">
      <nav className="sidebar" aria-label="Main">
        <div className="brand">data-platform</div>
        <a className="nav-item nav-item--active" href="#runs"><LayoutList size={16} aria-hidden="true" />Runs</a>
        <a className="nav-item" href="#jobs"><Clock size={16} aria-hidden="true" />Jobs</a>
        <a className="nav-item" href="#lineage"><Network size={16} aria-hidden="true" />Lineage</a>
        <a className="nav-item" href="#repos"><GitBranch size={16} aria-hidden="true" />Repositories</a>
        <a className="nav-item" href="#settings"><Settings size={16} aria-hidden="true" />Settings</a>
      </nav>
      <main className="main">
        <header className="toolbar">
          <h1>Runs</h1>
          <button className="btn btn--primary" type="button"><Play size={14} aria-hidden="true" />Run job</button>
        </header>
        <section className="kpis" aria-label="Summary">
          <div className="kpi"><span>Last 24h</span><strong>38 runs</strong></div>
          <div className="kpi"><span>Success rate</span><strong>94%</strong></div>
          <div className="kpi"><span>Median duration</span><strong>2m 31s</strong></div>
        </section>
        <table className="table">
          <thead><tr><th>Run</th><th>Job</th><th>Status</th><th>Triggered by</th><th>Branch</th><th>Duration</th></tr></thead>
          <tbody>
            {RUNS.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td><td>{r.job}</td><td><StatusBadge status={r.status} /></td>
                <td>{r.trigger}</td><td className="mono">{r.branch}</td><td className="mono">{r.duration}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </main>
    </div>
  );
}
