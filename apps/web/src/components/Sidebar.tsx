// The menu: grouped pages, search, the project and who is signed in. It folds to a rail of icons.
import { LogOut, PanelLeftClose, PanelLeftOpen, Search } from "lucide-react";
import { useCallback, useState } from "react";
import { NavLink } from "react-router-dom";
import { useAuth } from "../auth";
import { NAV, type NavGroup } from "../nav";
import { ProjectSwitcher } from "../project";
import { Brand } from "./Brand";

function Who() {
  const { me, signOut } = useAuth();
  return (
    <div className="who">
      <div className="who__name" title={me.user?.email ?? me.name}>
        {me.user?.name ?? me.name}
      </div>
      <div className="who__role">{me.role}</div>
      {me.kind === "user" && (
        <button className="btn btn--ghost who__out" type="button" title="Sign out" onClick={() => void signOut()}>
          <LogOut size={14} aria-hidden="true" />
          <span>Sign out</span>
        </button>
      )}
    </div>
  );
}

const MOD = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl";

/** Whether the menu is folded. The Studio starts folded, other pages open; each remembers the person's choice. */
export function useRail(studio: boolean): [boolean, (rail: boolean) => void] {
  const key = studio ? "dbtui.rail.studio" : "dbtui.rail";
  const [, redraw] = useState(0);
  const stored = localStorage.getItem(key);
  const set = useCallback(
    (rail: boolean) => {
      localStorage.setItem(key, rail ? "1" : "0");
      redraw((n) => n + 1);
    },
    [key],
  );
  return [stored === null ? studio : stored === "1", set];
}

interface Props {
  rail: boolean;
  onRail: (rail: boolean) => void;
  onSearch: () => void;
}

export function Sidebar({ rail, onRail, onSearch }: Props) {
  const { can } = useAuth();
  const items = NAV.filter((n) => can(n.role));
  const groups = [...new Set(items.map((n) => n.group))] as NavGroup[];
  const Toggle = rail ? PanelLeftOpen : PanelLeftClose;
  return (
    <nav className="sidebar" aria-label="Main">
      <Brand />
      <button className="palette-open" type="button" title="Search" onClick={onSearch}>
        <Search size={14} aria-hidden="true" />
        <span>Search…</span>
        <kbd>{MOD} K</kbd>
      </button>
      <ProjectSwitcher />
      {groups.map((group) => (
        <div className="nav-group" role="group" aria-label={group} key={group}>
          <div className="nav-group__title" aria-hidden="true">
            {group}
          </div>
          {items
            .filter((n) => n.group === group)
            .map(({ to, label, Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                title={rail ? label : undefined}
                className={({ isActive }) => `nav-item${isActive ? " nav-item--active" : ""}`}
              >
                <Icon size={16} aria-hidden="true" />
                <span>{label}</span>
              </NavLink>
            ))}
        </div>
      ))}
      <Who />
      <button
        className="nav-item sidebar__toggle"
        type="button"
        title={rail ? "Show the menu" : "Fold the menu"}
        aria-expanded={!rail}
        onClick={() => onRail(!rail)}
      >
        <Toggle size={16} aria-hidden="true" />
        <span>{rail ? "Show the menu" : "Fold the menu"}</span>
      </button>
    </nav>
  );
}
