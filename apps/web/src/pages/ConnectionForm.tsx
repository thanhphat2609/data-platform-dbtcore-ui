import { useState, type FormEvent } from "react";
import { api, type Adapter, type AdapterField, type Connection } from "../api";
import { ErrorBanner, Field } from "../components/ui";

type Values = Record<string, string>;

/** Same rule as the API: a field that depends on another one counts that one's default while it is unset. */
function isVisible(adapter: Adapter, f: AdapterField, values: Values): boolean {
  if (!f.show_if) return true;
  const [other, allowed] = f.show_if;
  const dep = adapter.fields.find((x) => x.name === other);
  const current = values[other] || (dep?.default == null ? "" : String(dep.default));
  return allowed.includes(current);
}

/** `id` and `aria-describedby` come from `Field`, which ties the label and hint to the box. */
function FieldInput({
  f,
  value,
  isSet,
  onChange,
  ...aria
}: {
  f: AdapterField;
  value: string;
  isSet: boolean;
  onChange: (v: string) => void;
  id?: string;
  "aria-describedby"?: string;
}) {
  const needed = f.required && f.default === null && !(f.type === "secret" && isSet);
  if (f.choices.length > 0 || f.type === "boolean") {
    const options: [string, string][] =
      f.type === "boolean"
        ? [
            ["true", "Yes"],
            ["false", "No"],
          ]
        : f.choices;
    const shown = value || (f.default === null ? "" : String(f.default));
    return (
      <select {...aria} value={shown} onChange={(e) => onChange(e.target.value)} required={needed}>
        {!shown && <option value="">Choose…</option>}
        {options.map(([v, label]) => (
          <option key={v} value={v}>
            {label}
          </option>
        ))}
      </select>
    );
  }
  const placeholder =
    f.type === "secret" && isSet ? "••••••••" : f.placeholder || (f.default !== null ? String(f.default) : "");
  if (f.multiline) {
    return (
      <textarea
        {...aria}
        className="mono"
        rows={5}
        autoComplete="off"
        spellCheck={false}
        value={value}
        placeholder={placeholder}
        required={needed}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  return (
    <input
      {...aria}
      type={f.type === "secret" ? "password" : f.type === "integer" ? "number" : "text"}
      autoComplete={f.type === "secret" ? "new-password" : "off"}
      value={value}
      placeholder={placeholder}
      required={needed}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

/** One form for create and edit. It shows the fields the chosen database (and sign-in method) needs. */
export function ConnectionForm({
  adapters,
  existing,
  onDone,
}: {
  adapters: Adapter[];
  existing?: Connection;
  onDone: () => void;
}) {
  const [adapterType, setAdapterType] = useState(existing?.adapter ?? adapters[0]?.type ?? "");
  const [name, setName] = useState(existing?.name ?? "");
  const [values, setValues] = useState<Values>(
    Object.fromEntries(Object.entries(existing?.config ?? {}).map(([k, v]) => [k, String(v)])),
  );
  const [error, setError] = useState<unknown>(null);
  const adapter = adapters.find((a) => a.type === adapterType);
  const fields = (adapter?.fields ?? []).filter((f) => isVisible(adapter as Adapter, f, values));

  async function submit(e: FormEvent) {
    e.preventDefault();
    const send = Object.fromEntries(fields.filter((f) => values[f.name]).map((f) => [f.name, values[f.name]]));
    try {
      if (existing) await api.updateConnection(existing.id, send);
      else await api.createConnection({ name, adapter: adapterType, values: send });
      onDone();
    } catch (err) {
      setError(err);
    }
  }

  const render = (f: AdapterField) => {
    const isSet = !!existing?.secrets_set.includes(f.name);
    const optional = !(f.required && f.default === null) && f.choices.length === 0;
    const stored = isSet ? "Stored encrypted. Leave empty to keep it." : "Stored encrypted, never shown again.";
    const hint = f.type === "secret" ? `${stored}${f.help ? ` ${f.help}` : ""}` : f.help || undefined;
    return (
      <Field key={f.name} label={`${f.label}${optional ? " (optional)" : ""}`} hint={hint}>
        <FieldInput
          f={f}
          value={values[f.name] ?? ""}
          isSet={isSet}
          onChange={(v) => setValues({ ...values, [f.name]: v })}
        />
      </Field>
    );
  };
  const advanced = fields.filter((f) => f.advanced);

  return (
    <form
      className="panel form-grid"
      onSubmit={submit}
      aria-label={existing ? `Edit ${existing.name}` : "New connection"}
    >
      {!existing && (
        <>
          <Field label="Name">
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="warehouse-prod" required />
          </Field>
          <Field label="Database type">
            <select
              value={adapterType}
              onChange={(e) => {
                setAdapterType(e.target.value);
                setValues({});
              }}
            >
              {adapters.map((a) => (
                <option key={a.type} value={a.type}>
                  {a.label}
                </option>
              ))}
            </select>
          </Field>
        </>
      )}
      {fields.filter((f) => !f.advanced).map(render)}
      {advanced.length > 0 && (
        <details className="form-advanced">
          <summary>More options</summary>
          <div className="form-grid">{advanced.map(render)}</div>
        </details>
      )}
      <div className="form-actions form-grid__wide">
        <button className="btn btn--primary" type="submit">
          {existing ? "Save" : "Create connection"}
        </button>
      </div>
      <ErrorBanner error={error} />
    </form>
  );
}
