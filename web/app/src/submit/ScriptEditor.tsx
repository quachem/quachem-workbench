// The code editor of the New job form's "Your script": CodeMirror 6 with Python highlighting, line
// numbers, undo history and Tab indenting by four spaces. Escape, then Tab, moves the focus out of the
// editor, and Ctrl+S (Cmd+S on a Mac) saves the text to a file. ScriptStep loads this module with
// import(), so the editor's code is a chunk of its own that loads when "Your script" is chosen.
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { python } from "@codemirror/lang-python";
import { indentUnit, syntaxHighlighting } from "@codemirror/language";
import { EditorState } from "@codemirror/state";
import { EditorView, highlightActiveLine, highlightActiveLineGutter, keymap, lineNumbers } from "@codemirror/view";
import { classHighlighter } from "@lezer/highlight";
import { useEffect, useRef } from "react";
import "./script-editor.css";

export interface ScriptEditorProps {
  value: string;
  /** Called with the whole text after each change the researcher makes. */
  onChange: (text: string) => void;
  /** Ctrl+S (Cmd+S) in the editor. */
  onSave: () => void;
  /** The editor's accessible name. */
  label: string;
  /** The id of the text that describes the editor, such as its keyboard hint. */
  describedBy?: string;
}

export default function ScriptEditor({ value, onChange, onSave, label, describedBy }: ScriptEditorProps) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  // The latest callbacks, so that the editor, made once, always calls the current ones.
  const latest = useRef({ onChange, onSave });
  latest.current = { onChange, onSave };

  useEffect(() => {
    const attributes: Record<string, string> = { "aria-label": label };
    if (describedBy) attributes["aria-describedby"] = describedBy;
    const editor = new EditorView({
      parent: host.current!,
      state: EditorState.create({ doc: value, extensions: [
        lineNumbers(), highlightActiveLine(), highlightActiveLineGutter(), history(), python(),
        syntaxHighlighting(classHighlighter), indentUnit.of("    "), EditorState.tabSize.of(4),
        keymap.of([{ key: "Mod-s", preventDefault: true, run: () => { latest.current.onSave(); return true; } },
          indentWithTab, ...defaultKeymap, ...historyKeymap]),
        EditorView.contentAttributes.of(attributes),
        EditorView.updateListener.of((update) => {
          if (update.docChanged) latest.current.onChange(update.state.doc.toString());
        }),
      ] }),
    });
    view.current = editor;
    return () => { editor.destroy(); view.current = null; };
    // The editor is made once; a new value arrives through the effect below.
  }, []);

  // A text from outside the editor, such as a template or an uploaded file, replaces what it holds.
  useEffect(() => {
    const editor = view.current;
    if (!editor) return;
    const now = editor.state.doc.toString();
    if (now !== value) editor.dispatch({ changes: { from: 0, to: now.length, insert: value } });
  }, [value]);

  return <div ref={host} className="script-editor h-[26rem] resize-y overflow-hidden rounded-lg border border-border" />;
}
