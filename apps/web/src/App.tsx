import { lazy, Suspense, useCallback, useMemo, useState } from "react";
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { Sidebar, useRail } from "./components/Sidebar";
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
import { ProjectProvider } from "./project";
import { CommandPalette } from "./keyboard/CommandPalette";
import { ShortcutHelp } from "./keyboard/ShortcutHelp";
import { useShortcuts } from "./keyboard/shortcuts";
import { NAV } from "./nav";

// The Studio carries the code editor: load it only when someone opens it.
const StudioPage = lazy(() => import("./pages/StudioPage").then((m) => ({ default: m.StudioPage })));

function Shell() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [palette, setPalette] = useState(false);
  const studio = pathname === "/studio";
  const [rail, setRail] = useRail(studio);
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
      <div className={`shell${rail ? " shell--rail" : ""}`}>
        <Sidebar rail={rail} onRail={setRail} onSearch={() => setPalette(true)} />
        <main className={`main${studio ? " main--full" : ""}`}>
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
