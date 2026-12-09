// Renders dbt's ANSI-colored log lines. Only SGR color codes are understood; everything
// else is dropped. Colors map to design tokens (see .ansi-* in styles/content.css), not raw values.
const COLORS: Record<string, string> = {
  "31": "red",
  "32": "green",
  "33": "yellow",
  "34": "blue",
  "36": "cyan",
  "90": "dim",
};
const SGR = /\u001b\[([0-9;]*)m/g;

// Lines from dbtui itself, also inside a task of a run with several: "[marts] [dbtui] ..."
const PLATFORM = /^(\[[a-z0-9_-]+\] )?\[dbtui\]/;

export function AnsiLine({ text }: { text: string }) {
  const parts: { text: string; cls: string }[] = [];
  let cls = "";
  let last = 0;
  for (const m of text.matchAll(SGR)) {
    if (m.index! > last) parts.push({ text: text.slice(last, m.index), cls });
    const codes = m[1].split(";").filter(Boolean);
    if (codes.length === 0 || codes.includes("0") || codes.includes("39")) cls = "";
    for (const code of codes) if (COLORS[code]) cls = `ansi-${COLORS[code]}`;
    last = m.index! + m[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), cls });
  return (
    <div className={PLATFORM.test(text) ? "log-line log-line--platform" : "log-line"}>
      {parts.map((p, i) =>
        p.cls ? (
          <span key={i} className={p.cls}>
            {p.text}
          </span>
        ) : (
          p.text
        ),
      )}
    </div>
  );
}
