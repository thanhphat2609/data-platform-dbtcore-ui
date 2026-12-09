// The "?" dialog: every keyboard shortcut, with the pages the caller's role can open.
import { useAuth } from "../auth";
import { Dialog } from "../components/Dialog";
import { NAV } from "../nav";

const MOD = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl";

const GENERAL: [string[], string][] = [
  [[MOD, "K"], "Command palette: pages, jobs, projects, runs, theme"],
  [["?"], "This list"],
  [["Esc"], "Close a dialog"],
];
const STUDIO: [string[], string][] = [
  [[MOD, "S"], "Save the file"],
  [[MOD, "Enter"], "Preview the model or scratch query"],
];

function Rows({ rows }: { rows: [string[], string][] }) {
  return (
    <dl className="shortcuts">
      {rows.map(([keys, what]) => (
        <div key={what} className="shortcuts__row">
          <dt>
            {keys.map((k, i) => (
              <kbd key={i}>{k}</kbd>
            ))}
          </dt>
          <dd>{what}</dd>
        </div>
      ))}
    </dl>
  );
}

export function ShortcutHelp({ onClose }: { onClose: () => void }) {
  const { can } = useAuth();
  const pages: [string[], string][] = NAV.filter((n) => can(n.role)).map((n) => [["g", n.key], n.label]);
  return (
    <Dialog label="Keyboard shortcuts" onClose={onClose} className="dialog--help">
      <div className="dialog__head">
        <h2>Keyboard shortcuts</h2>
        <button className="btn btn--ghost" type="button" onClick={onClose}>
          Close
        </button>
      </div>
      <div className="shortcuts__cols">
        <section>
          <h3>Anywhere</h3>
          <Rows rows={GENERAL} />
          {can("developer") && (
            <>
              <h3>In the Studio editor</h3>
              <Rows rows={STUDIO} />
            </>
          )}
        </section>
        <section>
          <h3>Go to (press g, then the key)</h3>
          <Rows rows={pages} />
        </section>
      </div>
    </Dialog>
  );
}
