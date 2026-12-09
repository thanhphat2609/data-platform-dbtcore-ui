// The signed-in caller. Shows the sign-in page until there is one; `can()` hides what a role cannot do.
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { ApiError, UNAUTHORIZED } from "./api";
import { access, ROLES, type Me, type Role } from "./api-access";
import { SignInPage } from "./pages/SignInPage";

interface Auth {
  me: Me;
  can: (role: Role) => boolean;
  signOut: () => Promise<void>;
  reload: () => Promise<void>;
}

const AuthContext = createContext<Auth | null>(null);

export function useAuth(): Auth {
  const auth = useContext(AuthContext);
  if (!auth) throw new Error("useAuth outside AuthProvider");
  return auth;
}

/** Renders children only for callers with at least `role`. The API enforces the same rule. */
export function Can({ role, children }: { role: Role; children: ReactNode }) {
  return useAuth().can(role) ? <>{children}</> : null;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null | undefined>(undefined); // undefined: loading; null: signed out
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      setMe(await access.me());
      setError(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setMe(null);
      else setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void reload();
    const signedOut = () => setMe(null);
    window.addEventListener(UNAUTHORIZED, signedOut);
    return () => window.removeEventListener(UNAUTHORIZED, signedOut);
  }, [reload]);

  if (error) return <p className="banner banner--error">Could not reach the API: {error}</p>;
  if (me === undefined) return null;
  if (me === null) return <SignInPage onSignedIn={reload} />;
  const value: Auth = {
    me,
    can: (role) => ROLES.indexOf(me.role) >= ROLES.indexOf(role),
    signOut: async () => {
      await access.logout().catch(() => undefined);
      setMe(null);
    },
    reload,
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
