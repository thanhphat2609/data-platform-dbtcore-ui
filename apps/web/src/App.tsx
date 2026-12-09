import { LogOut, Search } from "lucide-react";
import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Loading, NotFound } from "./components/ui";
import { AuditPage } from "./pages/AuditPage";
import { ConnectionsPage } from "./pages/ConnectionsPage";
import { JobsPage } from "./pages/JobsPage";
import { LineagePage } from "./pages/LineagePage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UsersPage } from "./pages/UsersPage";
import { ProjectProvider, ProjectSwitcher } from "./project";
import { PRODUCT_NAME } from "./brand";
import { CommandPalette } from "./keyboard/CommandPalette";
import { ShortcutHelp } from "./keyboard/ShortcutHelp";
import { useShortcuts } from "./keyboard/shortcuts";
import { NAV } from "./nav";

// The Studio carries the code editor: load it only when someone opens it.
const StudioPage = lazy(() => import("./pages/StudioPage").then((m) => ({ default: m.StudioPage })));

function Who() {
  const { me, signOut } = useAuth();
  return (
    <div className="who">
      <div className="who__name" title={me.user?.email ?? me.name}>
        {me.user?.name ?? me.name}
      </div>
      <div className="who__role">{me.role}</div>
      {me.kind === "user" && (
        <button className="btn btn--ghost who__out" type="button" onClick={() => void signOut()}>
          <LogOut size={14} aria-hidden="true" />
          Sign out
        </button>
      )}
    </div>
  );
}

const MOD = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl";

function Shell() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [palette, setPalette] = useState(false);
  const [help, setHelp] = useState(false);
  const showHelp = useCallback(() => {
    setPalette(false);
    setHelp(true);
  }, []);
  const handlers = useMemo(
    () => ({
      palette: () => setPalette((p) => !p),
      help: showHelp,
      go: (key: string) => {
        const item = NAV.find((n) => n.key === key && can(n.role));
        if (item) navigate(item.to);
        return Boolean(item);
      },
    }),
    [can, navigate, showHelp],
  );
  useShortcuts(handlers);
  return (
    <ProjectProvider>
      <div className="shell">
        <nav className="sidebar" aria-label="Main">
          <div className="brand">{PRODUCT_NAME}</div>
          <button className="palette-open" type="button" onClick={() => setPalette(true)}>
            <Search size={14} aria-hidden="true" />
            Search…
            <kbd>{MOD} K</kbd>
          </button>
          <ProjectSwitcher />
          {NAV.filter((n) => can(n.role)).map(({ to, label, Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) => `nav-item${isActive ? " nav-item--active" : ""}`}
            >
              <Icon size={16} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
          <Who />
        </nav>
        <main className="main">
          <ErrorBoundary key={pathname}>
            <Routes>
              <Route path="/" element={<RunsPage />} />
              <Route path="/runs/:runId" element={<RunDetailPage />} />
              <Route path="/jobs" element={<JobsPage />} />
              <Route path="/lineage" element={<LineagePage />} />
              <Route
                path="/studio"
                element={
                  <Suspense fallback={<Loading what="the Studio" />}>
                    <StudioPage />
                  </Suspense>
                }
              />
              <Route path="/projects" element={<ProjectsPage />} />
              <Route path="/connections" element={<ConnectionsPage />} />
              {can("admin") && <Route path="/users" element={<UsersPage />} />}
              {can("admin") && <Route path="/audit" element={<AuditPage />} />}
              <Route path="/settings" element={<SettingsPage />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </ErrorBoundary>
        </main>
      </div>
      {palette && <CommandPalette onClose={() => setPalette(false)} onHelp={showHelp} />}
      {help && <ShortcutHelp onClose={() => setHelp(false)} />}
    </ProjectProvider>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Shell />
      </AuthProvider>
    </BrowserRouter>
  );
}
