// The Studio's bottom panel: query results, the dbt terminal, and the branch's changes.
import type { ReactNode } from "react";
import type { StudioApi, Workspace } from "../../api-studio";
import { TerminalPanel } from "./TerminalPanel";

export type Tab = "output" | "terminal" | "changes";

export function BottomPanel({
  tab,
  onTab,
  ws,
  client,
  path,
  changeCount,
  results,
  changes,
}: {
  tab: Tab;
  onTab: (tab: Tab) => void;
  ws: Workspace;
  client: StudioApi;
  path: string;
  changeCount: number;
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
      <div className="segmented" role="group" aria-label="Panel">
        {button("output", "Results")}
        {button("terminal", "Terminal")}
        {button("changes", `Changes${changeCount ? ` (${changeCount})` : ""}`)}
      </div>
      {/* Always mounted, so a command's output keeps streaming while another tab is shown. */}
      <div className="studio__tab" hidden={tab !== "terminal"}>
        <TerminalPanel client={client} path={path} branch={ws.branch ?? ""} schema={ws.dev_schema} />
      </div>
      {tab === "output" && results}
      {tab === "changes" && changes}
    </div>
  );
}
