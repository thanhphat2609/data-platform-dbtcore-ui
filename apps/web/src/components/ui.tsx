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

export { Empty, ErrorBanner, Loading, NotFound } from "./states";

/** A page's title, what stands right beside it (a status), and its actions on the right. */
export function PageHeader({ title, beside, children }: { title: string; beside?: ReactNode; children?: ReactNode }) {
  return (
    <header className="toolbar">
      <div className="toolbar__title">
        <h1>{title}</h1>
        {beside}
      </div>
      <div className="toolbar__actions">{children}</div>
    </header>
  );
}

/** Load data; reload() refetches. With intervalMs, refetches while `poll` is true. `loading` is true until the
 * first answer (data or error). */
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
  return { data, error, reload, loading: data === null && error === null };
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
