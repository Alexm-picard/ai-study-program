import { C } from './index';

export function EditorStyles() {
  return (
    <style>{`
      .ProseMirror { outline: none; min-height: 300px; }
      .ProseMirror h1 { font-family: 'Kalam', cursive; font-size: 2em; font-weight: 700; color: ${C.ink}; margin: 0.6em 0 0.3em; line-height: 1.2; }
      .ProseMirror h2 { font-family: 'Kalam', cursive; font-size: 1.5em; font-weight: 700; color: ${C.navy}; margin: 0.6em 0 0.3em; }
      .ProseMirror h3 { font-family: 'Kalam', cursive; font-size: 1.2em; font-weight: 700; color: ${C.inkLight}; margin: 0.6em 0 0.2em; }
      /* All block-level lines must be exactly lineHeight (32px) tall so
         each text baseline lands on a notebook rule. Any margin breaks
         the alignment after the first line. */
      .ProseMirror p { margin: 0; }
      .ProseMirror ul, .ProseMirror ol { padding-left: 1.5em; margin: 0; }
      .ProseMirror ul { list-style: disc; }
      .ProseMirror ul ul { list-style: circle; }
      .ProseMirror ul ul ul { list-style: square; }
      .ProseMirror ol { list-style: decimal; }
      .ProseMirror li { margin: 0; }
      .ProseMirror li > p { margin: 0; }
      .ProseMirror blockquote { border-left: 3px solid ${C.navy}; padding-left: 12px; color: ${C.inkLight}; margin: 0.5em 0; font-style: italic; }
      .ProseMirror code { font-family: ui-monospace, monospace; background: rgba(99,102,241,0.08); padding: 1px 4px; border-radius: 3px; font-size: 0.9em; }
      .ProseMirror pre { background: #1e1e2e; color: #cdd6f4; border-radius: 4px; padding: 12px 16px; font-family: ui-monospace, monospace; font-size: 0.85em; overflow-x: auto; margin: 0.5em 0; }
      .ProseMirror pre code { background: none; padding: 0; color: inherit; }
      .ProseMirror hr { border: none; border-top: 2px solid ${C.borderColor}; margin: 1em 0; }
      .collaboration-cursor__caret { position: relative; margin-left: -1px; margin-right: -1px; border-left: 2px solid; border-right: 2px solid; word-break: normal; pointer-events: none; }
      .collaboration-cursor__label { position: absolute; top: -1.4em; left: -2px; font-size: 10px; font-family: 'Patrick Hand', cursive; font-weight: 700; white-space: nowrap; color: #fff; padding: 1px 4px; border-radius: 3px; user-select: none; pointer-events: none; }
      .ProseMirror .katex-display { margin: 0.5em 0; overflow-x: auto; }
      .ProseMirror .math-node { cursor: pointer; }
      .ProseMirror .math-node.ProseMirror-selectednode { outline: 2px solid ${C.navy}; border-radius: 2px; }
    `}</style>
  );
}
