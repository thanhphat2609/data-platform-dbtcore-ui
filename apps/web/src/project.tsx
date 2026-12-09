// The project picked in the sidebar. Runs, Jobs and Projects show only that project ("" = all).
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Project } from "./api";

const KEY = "dbtui.project";

interface ProjectContextValue {
  projects: Project[] | null; // null while loading, or when loading failed (see error)
  error: unknown;
  projectId: string; // "" = all projects
  project: Project | null;
  setProjectId: (id: string) => void;
  reload: () => Promise<void>;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [projectId, setId] = useState(() => localStorage.getItem(KEY) ?? "");
  const setProjectId = useCallback((id: string) => {
    setId(id);
    localStorage.setItem(KEY, id);
  }, []);
  const reload = useCallback(
    () =>
      api.projects().then(
        (p) => {
          setProjects(p);
          setError(null);
        },
        (e) => {
          setProjects(null);
          setError(e);
        },
      ),
    [],
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  // A remembered project that no longer exists falls back to all projects.
  const project = projects?.find((p) => p.id === projectId) ?? null;
  useEffect(() => {
    if (projects && projectId && !project) setProjectId("");
  }, [projects, projectId, project, setProjectId]);
  return (
    <ProjectContext.Provider
      value={{ projects, error, projectId: project ? projectId : "", project, setProjectId, reload }}
    >
      {children}
    </ProjectContext.Provider>
  );
}

export function useProject(): ProjectContextValue {
  const value = useContext(ProjectContext);
  if (!value) throw new Error("useProject outside ProjectProvider");
  return value;
}

export function ProjectSwitcher() {
  const { projects, projectId, setProjectId } = useProject();
  return (
    <div className="project-switcher">
      <label className="field__label" htmlFor="project-switcher">
        Project
      </label>
      <select id="project-switcher" value={projectId} onChange={(e) => setProjectId(e.target.value)}>
        <option value="">All projects</option>
        {projects?.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name}
          </option>
        ))}
      </select>
    </div>
  );
}
