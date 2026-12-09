import { Link } from "react-router-dom";
import type { Project } from "../../api";
import { Empty, ErrorBanner, Loading, PageHeader } from "../../components/ui";

/** The Studio before it has a project: loading, the error, or a pointer to the Projects page. */
export function NoProject({ projects, error: projectsError }: { projects: Project[] | null; error: unknown }) {
  return (
    <>
      <PageHeader title="Studio" />
      {projectsError ? (
        <ErrorBanner error={projectsError} />
      ) : !projects ? (
        <Loading what="projects" />
      ) : (
        <Empty
          title="No projects yet"
          action={
            <Link className="btn btn--secondary" to="/projects">
              Go to Projects
            </Link>
          }
        >
          The Studio edits a project&apos;s files on your own branch: add a project first.
        </Empty>
      )}
    </>
  );
}
