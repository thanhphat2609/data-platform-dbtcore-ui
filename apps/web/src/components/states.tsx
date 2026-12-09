// The states every page shares: loading, empty, error, not found. One look and one wording everywhere.
import { AlertCircle, Compass, Loader2, RotateCw, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../api";

/** Plain words for an error, and what to do about it. */
export function describeError(error: unknown): { message: string; advice?: string } {
  if (error instanceof ApiError) {
    if (error.status === 401) return { message: "Your session has ended.", advice: "Sign in again." };
    if (error.status === 403) return { message: error.message, advice: "Ask an admin if you need this." };
    if (error.status === 404) return { message: error.message || "Not found.", advice: "It may have been deleted." };
    if (error.status >= 500) {
      return {
        message: `The server could not do this (${error.status}).`,
        advice: "Try again. If it keeps happening, an admin can check the API logs.",
      };
    }
    return { message: error.message };
  }
  if (error instanceof TypeError) {
    // fetch() rejects with a TypeError when the server cannot be reached at all.
    return { message: "Cannot reach the server.", advice: "Check your connection, then try again." };
  }
  return { message: error instanceof Error ? error.message : String(error) };
}

export function ErrorBanner({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  if (!error) return null;
  const { message, advice } = describeError(error);
  return (
    <div className="banner banner--error" role="alert">
      <AlertCircle size={16} aria-hidden="true" />
      <span className="banner__text">
        {message}
        {advice && <span className="banner__advice"> {advice}</span>}
      </span>
      {onRetry && (
        <button className="btn btn--ghost banner__action" type="button" onClick={onRetry}>
          <RotateCw size={14} aria-hidden="true" />
          Try again
        </button>
      )}
    </div>
  );
}

/** Shown while a page's data loads. Appears after a short delay, so fast loads do not flash. */
export function Loading({ what = "" }: { what?: string }) {
  return (
    <div className="loading" role="status">
      <Loader2 size={16} className="spin" aria-hidden="true" />
      Loading{what ? ` ${what}` : ""}…
    </div>
  );
}

/** Nothing to show yet: say why, and what to do next. */
export function Empty({
  title,
  icon: Icon,
  action,
  children,
}: {
  title?: string;
  icon?: LucideIcon;
  action?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      {Icon && <Icon size={24} className="empty__icon" aria-hidden="true" />}
      {title && <p className="empty__title">{title}</p>}
      {children && <div className="empty__text">{children}</div>}
      {action && <div className="empty__action">{action}</div>}
    </div>
  );
}

export function NotFound() {
  return (
    <Empty
      icon={Compass}
      title="Page not found"
      action={
        <Link className="btn btn--secondary" to="/">
          Go to Runs
        </Link>
      }
    >
      The address may be mistyped, or the page has moved. Press{" "}
      <span className="nowrap">
        <kbd>Ctrl</kbd> <kbd>K</kbd>
      </span>{" "}
      to search.
    </Empty>
  );
}
