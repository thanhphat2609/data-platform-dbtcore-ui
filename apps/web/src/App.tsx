import { Database, FolderGit2, LayoutList, Settings } from "lucide-react";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { ConnectionsPage } from "./pages/ConnectionsPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { RunDetailPage } from "./pages/RunDetailPage";
import { RunsPage } from "./pages/RunsPage";
import { SettingsPage } from "./pages/SettingsPage";

const NAV = [
  { to: "/", label: "Runs", Icon: LayoutList, end: true },
  { to: "/projects", label: "Projects", Icon: FolderGit2, end: false },
  { to: "/connections", label: "Connections", Icon: Database, end: false },
  { to: "/settings", label: "Settings", Icon: Settings, end: false },
];

export default function App() {
  return (
    <BrowserRouter>
      <div className="shell">
        <nav className="sidebar" aria-label="Main">
          <div className="brand">data-platform</div>
          {NAV.map(({ to, label, Icon, end }) => (
            <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-item${isActive ? " nav-item--active" : ""}`}>
              <Icon size={16} aria-hidden="true" />{label}
            </NavLink>
          ))}
        </nav>
        <main className="main">
          <Routes>
            <Route path="/" element={<RunsPage />} />
            <Route path="/runs/:runId" element={<RunDetailPage />} />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/connections" element={<ConnectionsPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<p>Page not found.</p>} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
