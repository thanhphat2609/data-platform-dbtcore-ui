import { Can } from "../auth";
import { FolderGit2, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { Empty, ErrorBanner, Loading, PageHeader, useLoad } from "../components/ui";
import { useProject } from "../project";
import { NewEnvironmentForm } from "./projects/EnvironmentForm";
import { NewProjectForm } from "./projects/NewProjectForm";
import { RepoAccess } from "./projects/RepoAccess";

export function ProjectsPage() {
  const { projects: all, error: loadError, project: selected, setProjectId, reload } = useProject();
  const connections = useLoad(() => api.connections());
  const [creating, setCreating] = useState(false);
  const [addingTo, setAddingTo] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const act = (p: Promise<unknown>) =>
    p.then(() => {
      setError(null);
      void reload();
    }, setError);
  const shown = selected ? [selected] : all;

  return (
    <>
      <PageHeader title="Projects">
        <Can role="admin">
          <button
            className="btn btn--primary"
            type="button"
            onClick={() => setCreating((c) => !c)}
            aria-expanded={creating}
          >
            <Plus size={14} aria-hidden="true" />
            New project
          </button>
        </Can>
      </PageHeader>
      {creating && (
        <NewProjectForm
          onDone={(p) => {
            setCreating(false);
            void reload().then(() => setProjectId(p.id));
          }}
        />
      )}
      <ErrorBanner error={loadError} onRetry={() => void reload()} />
      <ErrorBanner error={error} />
      {selected && all && all.length > 1 && (
        <p className="muted small">
          Showing {selected.name}.{" "}
          <button className="link-button" type="button" onClick={() => setProjectId("")}>
            Show all projects
          </button>
        </p>
      )}
      {!all && !loadError && <Loading what="projects" />}
      {all?.length === 0 && (
        <Empty
          icon={FolderGit2}
          title="No projects yet"
          action={
            <Can role="admin">
              <button className="btn btn--primary" type="button" onClick={() => setCreating(true)}>
                <Plus size={14} aria-hidden="true" />
                New project
              </button>
            </Can>
          }
        >
          A project is a git repository plus the folder that holds <code>dbt_project.yml</code>. Add a connection first
          so its environments have a warehouse.
        </Empty>
      )}
      {shown?.map((p) => (
        <section key={p.id} className="card" aria-label={`Project ${p.name}`}>
          <header className="card__header">
            <div>
              <h2>
                <FolderGit2 size={16} aria-hidden="true" />
                {p.name}
              </h2>
              <p className="mono muted">
                {p.git_url}
                {p.subdir ? ` · ${p.subdir}` : ""}
              </p>
            </div>
            <div className="toolbar__actions">
              <Can role="admin">
                <button
                  className="btn btn--secondary"
                  type="button"
                  onClick={() => setAddingTo(addingTo === p.id ? null : p.id)}
                >
                  <Plus size={14} aria-hidden="true" />
                  Environment
                </button>
              </Can>
              <Can role="admin">
                <button
                  className="btn btn--icon"
                  type="button"
                  aria-label={`Delete project ${p.name}`}
                  onClick={() => confirm(`Delete project ${p.name}?`) && act(api.deleteProject(p.id))}
                >
                  <Trash2 size={14} aria-hidden="true" />
                </button>
              </Can>
            </div>
          </header>
          <RepoAccess project={p} onChanged={() => void reload()} />
          {p.environments.length > 0 ? (
            <table className="table table--inner">
              <thead>
                <tr>
                  <th>Environment</th>
                  <th>Branch</th>
                  <th>Connection</th>
                  <th>Target schema</th>
                  <th>Threads</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {p.environments.map((e) => (
                  <tr key={e.id}>
                    <td>
                      <span className="pill">{e.name}</span>
                    </td>
                    <td className="mono">{e.git_branch}</td>
                    <td>{e.connection_name}</td>
                    <td className="mono">{e.target_schema}</td>
                    <td className="mono">{e.threads}</td>
                    <td className="cell-actions">
                      <Can role="admin">
                        <button
                          className="btn btn--icon"
                          type="button"
                          aria-label={`Delete environment ${e.name}`}
                          onClick={() => confirm(`Delete environment ${e.name}?`) && act(api.deleteEnvironment(e.id))}
                        >
                          <Trash2 size={14} aria-hidden="true" />
                        </button>
                      </Can>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <p className="muted card__body">No environments. Add one (for example qa and prod) to run this project.</p>
          )}
          {addingTo === p.id && connections.data && (
            <div className="card__body">
              <NewEnvironmentForm
                project={p}
                connections={connections.data}
                onDone={() => {
                  setAddingTo(null);
                  void reload();
                }}
              />
            </div>
          )}
        </section>
      ))}
    </>
  );
}
