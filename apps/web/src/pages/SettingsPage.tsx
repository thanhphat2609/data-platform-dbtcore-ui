import { CheckCircle2, XCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, getToken, setToken } from "../api";
import { Field, PageHeader } from "../components/ui";

export function SettingsPage() {
  const [token, setTokenValue] = useState(getToken());
  const [result, setResult] = useState<"ok" | "bad" | null>(null);

  async function save(e: FormEvent) {
    e.preventDefault();
    setToken(token.trim());
    try { await api.projects(); setResult("ok"); } catch { setResult("bad"); }
  }

  return (
    <>
      <PageHeader title="Settings" />
      <form className="panel form-grid" onSubmit={save} aria-label="API token">
        <Field label="API token" hint="One of DBTUI_API_TOKENS. Stored in this browser only.">
          <input type="password" className="mono" value={token} onChange={(e) => setTokenValue(e.target.value)} autoComplete="off" />
        </Field>
        <div className="form-actions"><button className="btn btn--primary" type="submit">Save and test</button></div>
        {result === "ok" && <p className="badge badge--success" role="status"><CheckCircle2 size={14} aria-hidden="true" />Token works</p>}
        {result === "bad" && <p className="badge badge--failed" role="status"><XCircle size={14} aria-hidden="true" />Token rejected</p>}
      </form>
    </>
  );
}
