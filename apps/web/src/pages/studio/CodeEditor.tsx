// A CodeMirror editor for one file. Colors come from the design tokens (CSS variables), so it follows
// light and dark mode. Ctrl/Cmd+S saves, Ctrl/Cmd+Enter previews.
import { sql } from "@codemirror/lang-sql";
import { yaml } from "@codemirror/lang-yaml";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { Compartment, EditorState, type Extension } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { tags as t } from "@lezer/highlight";
import { basicSetup } from "codemirror";
import { useEffect, useRef } from "react";

const highlight = HighlightStyle.define([
  { tag: [t.keyword, t.operatorKeyword, t.modifier], color: "var(--color-primary)", fontWeight: "600" },
  { tag: [t.string, t.special(t.string)], color: "var(--status-success)" },
  { tag: [t.number, t.bool, t.null], color: "var(--color-accent)" },
  { tag: [t.comment, t.lineComment, t.blockComment], color: "var(--color-muted-foreground)", fontStyle: "italic" },
  { tag: [t.propertyName, t.definition(t.propertyName)], color: "var(--color-secondary)" },
  { tag: [t.typeName, t.function(t.variableName)], color: "var(--status-cancelled)" },
]);

const theme = EditorView.theme({
  "&": { height: "100%", fontSize: "13px", backgroundColor: "var(--color-card)", color: "var(--color-foreground)" },
  ".cm-scroller": { fontFamily: "var(--font-heading)", lineHeight: "1.55" },
  ".cm-content": { caretColor: "var(--color-primary)" },
  ".cm-gutters": {
    backgroundColor: "var(--color-muted)",
    color: "var(--color-muted-foreground)",
    border: "none",
  },
  ".cm-activeLine, .cm-activeLineGutter": {
    backgroundColor: "color-mix(in srgb, var(--color-muted) 60%, transparent)",
  },
  "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": {
    backgroundColor: "color-mix(in srgb, var(--color-primary) 25%, transparent)",
  },
  "&.cm-focused": { outline: "2px solid var(--color-ring)", outlineOffset: "-2px" },
  ".cm-matchingBracket": { backgroundColor: "color-mix(in srgb, var(--color-accent) 30%, transparent)" },
});

function language(path: string): Extension {
  if (/\.ya?ml$/i.test(path)) return yaml();
  if (/\.sql$/i.test(path) || path === "") return sql();
  return [];
}

interface Props {
  path: string; // "" = the scratch query
  value: string;
  onChange: (value: string) => void;
  onSave: () => void;
  onPreview: () => void;
  readOnly?: boolean;
  label: string;
}

export function CodeEditor({ path, value, onChange, onSave, onPreview, readOnly = false, label }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const lang = useRef(new Compartment());
  const editable = useRef(new Compartment());
  const handlers = useRef({ onChange, onSave, onPreview });
  handlers.current = { onChange, onSave, onPreview };

  useEffect(() => {
    const v = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: value,
        extensions: [
          keymap.of([
            { key: "Mod-s", preventDefault: true, run: () => (handlers.current.onSave(), true) },
            { key: "Mod-Enter", preventDefault: true, run: () => (handlers.current.onPreview(), true) },
          ]),
          basicSetup,
          theme,
          syntaxHighlighting(highlight),
          lang.current.of(language(path)),
          editable.current.of(EditorState.readOnly.of(readOnly)),
          EditorView.contentAttributes.of({ "aria-label": label }),
          EditorView.updateListener.of((u) => {
            if (u.docChanged) handlers.current.onChange(u.state.doc.toString());
          }),
        ],
      }),
    });
    view.current = v;
    return () => v.destroy();
    // The editor is created once; the effects below keep it in step with the props.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    view.current?.dispatch({ effects: lang.current.reconfigure(language(path)) });
  }, [path]);
  useEffect(() => {
    view.current?.dispatch({ effects: editable.current.reconfigure(EditorState.readOnly.of(readOnly)) });
  }, [readOnly]);
  useEffect(() => {
    const v = view.current;
    if (v && v.state.doc.toString() !== value)
      v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: value } });
  }, [value]);
  useEffect(() => {
    view.current?.contentDOM.setAttribute("aria-label", label);
  }, [label]);

  return <div className="studio-editor" ref={host} />;
}
