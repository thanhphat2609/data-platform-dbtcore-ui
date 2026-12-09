// Catches a page that crashes while rendering, so the rest of the app keeps working. Keyed by the page's
// path in App.tsx: moving to another page starts it afresh.
import { Bug, RotateCw } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";
import { PRODUCT_NAME } from "../brand";
import { Empty } from "./states";

type State = { error: Error | null };

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Page crashed:", error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    // A lazy page whose file is gone: the app was updated while this tab was open.
    const stale = /dynamically imported module|Loading chunk|Failed to fetch/i.test(error.message);
    return (
      <Empty
        icon={Bug}
        title={stale ? `${PRODUCT_NAME} was updated` : "This page ran into a problem"}
        action={
          <button className="btn btn--secondary" type="button" onClick={() => window.location.reload()}>
            <RotateCw size={14} aria-hidden="true" />
            Reload
          </button>
        }
      >
        {stale ? "Reload to get the new version." : "Reload the page. If it happens again, tell your admin: "}
        {!stale && <code>{error.message}</code>}
      </Empty>
    );
  }
}
