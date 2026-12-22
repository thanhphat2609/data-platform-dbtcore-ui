// The Studio's bottom panel: query results, the dbt terminal, and the branch's changes.
import type { ReactNode } from "react";

export type Tab = "output" | "terminal" | "changes";

export function BottomPanel({
  tab,
  onTab,
  changeCount,
  terminal,
  results,
  changes,
}: {
  tab: Tab;
  onTab: (tab: Tab) => void;
  changeCount: number;
  terminal: ReactNode;
  results: ReactNode;
  changes: ReactNode;
}) {
  const button = (value: Tab, label: string) => (
    <button type="button" aria-pressed={tab === value} onClick={() => onTab(value)}>
      {label}
    </button>
  );
  return (
    <div className="studio__bottom">
      <div className="panel-tabs" role="group" aria-label="Panel">
        {button("output", "Results")}
        {button("terminal", "Terminal")}
        {button("changes", `Changes${changeCount ? ` (${changeCount})` : ""}`)}
      </div>
      {tab === "terminal" && terminal}
      {tab === "output" && results}
      {tab === "changes" && changes}
    </div>
  );
}
