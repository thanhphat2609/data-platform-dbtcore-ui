import { type GitAuth } from "../../api";
import { Field } from "../../components/ui";
import { GIT_AUTH_LABEL } from "../../format";

export const ACCESS_HINT: Record<GitAuth, string> = {
  none: "Public repository, or one this server can already reach",
  deploy_key: "We generate an SSH key; add its public half to the repository (read-only). Needs a git@… URL",
  token: "HTTPS token with read access, e.g. a GitHub fine-grained token. Needs an https:// URL",
  github_app: "Short-lived tokens from the GitHub App configured in Settings. Needs an https://github.com/… URL",
};

export function AccessFields({
  mode,
  setMode,
  token,
  setToken,
  username,
  setUsername,
  tokenSet,
}: {
  mode: GitAuth;
  setMode: (m: GitAuth) => void;
  token: string;
  setToken: (t: string) => void;
  username: string;
  setUsername: (u: string) => void;
  tokenSet: boolean;
}) {
  return (
    <>
      <Field label="Repository access" hint={ACCESS_HINT[mode]}>
        <select value={mode} onChange={(e) => setMode(e.target.value as GitAuth)}>
          {(Object.keys(ACCESS_HINT) as GitAuth[]).map((m) => (
            <option key={m} value={m}>
              {GIT_AUTH_LABEL[m]}
            </option>
          ))}
        </select>
      </Field>
      {mode === "token" && (
        <>
          <Field
            label="Token"
            hint={tokenSet ? "Stored. Leave empty to keep it" : "Stored encrypted; never shown again"}
          >
            <input
              type="password"
              className="mono"
              value={token}
              autoComplete="off"
              onChange={(e) => setToken(e.target.value)}
              required={!tokenSet}
            />
          </Field>
          <Field label="Username" hint="Leave empty for GitHub (x-access-token)">
            <input className="mono" value={username} autoComplete="off" onChange={(e) => setUsername(e.target.value)} />
          </Field>
        </>
      )}
    </>
  );
}
