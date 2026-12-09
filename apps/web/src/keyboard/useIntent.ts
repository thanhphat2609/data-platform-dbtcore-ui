import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import type { NavIntent } from "../nav";

/** Calls `apply` with the intent of each navigation that carries one (navigate(path, { state: intent })). */
export function useIntent(apply: (intent: NavIntent) => void) {
  const location = useLocation();
  const intent = location.state as NavIntent | null;
  useEffect(() => {
    if (intent?.open || intent?.edit) apply(intent);
    // Once per navigation: location.key changes with each one, even to the same page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.key]);
}
