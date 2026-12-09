import { AlertCircle } from "lucide-react";
import {
  cloneElement,
  isValidElement,
  useCallback,
  useEffect,
  useId,
  useState,
  type ReactElement,
  type ReactNode,
} from "react";

export function ErrorBanner({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <div className="banner banner--error" role="alert">
      <AlertCircle size={16} aria-hidden="true" />
      {error instanceof Error ? error.message : String(error)}
    </div>
  );
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="toolbar">
      <h1>{title}</h1>
      <div className="toolbar__actions">{children}</div>
    </header>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

/** Load data; reload() refetches. With intervalMs, refetches while `poll` is true. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[] = [], intervalMs = 0, poll = false) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const reload = useCallback(
    () =>
      load().then((d) => {
        setData(d);
        setError(null);
      }, setError),
    deps,
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  useEffect(() => {
    if (!intervalMs || !poll) return;
    const t = setInterval(() => void reload(), intervalMs);
    return () => clearInterval(t);
  }, [intervalMs, poll, reload]);
  return { data, error, reload };
}

/** A labelled form control. The label and hint are tied to the control by id, so the control's
 * accessible name is just the label (a wrapping <label> would also include a select's value). */
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactElement }) {
  const auto = useId();
  const props = isValidElement<{ id?: string }>(children) ? children.props : {};
  const id = props.id ?? auto;
  const hintId = `${id}-hint`;
  return (
    <div className="field">
      <label className="field__label" htmlFor={id}>
        {label}
      </label>
      {cloneElement(children as ReactElement<Record<string, unknown>>, {
        id,
        "aria-describedby": hint ? hintId : undefined,
      })}
      {hint && (
        <span className="field__hint" id={hintId}>
          {hint}
        </span>
      )}
    </div>
  );
}
