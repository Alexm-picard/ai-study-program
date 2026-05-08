import { EditorContent } from '@tiptap/react';
import type { Editor } from '@tiptap/react';
import type { EditorDoc } from '../../types';
import type { FormatPreset } from './index';
import { C, notebookBgStyle, graphCardStyle, EditorToolbar } from './index';

interface EditorAreaProps {
  activeDoc: EditorDoc | null;
  editor: Editor | null;
  isReadOnly: boolean;
  loadingDoc: boolean;
  titleInput: string;
  onTitleChange: (value: string) => void;
  onTitleBlur: () => void;
  presetOpen: boolean;
  setPresetOpen: (v: boolean | ((p: boolean) => boolean)) => void;
  applyPreset: (preset: FormatPreset) => void;
  grammarEnabled: boolean;
  setGrammarEnabled: (v: (g: boolean) => boolean) => void;
  liveWordCount: number | null;
  saveStatus: 'saved' | 'saving' | 'unsaved';
  coachOpen: boolean;
  onShareClick: () => void;
  onCoachToggle: () => void;
  onNewDoc: () => void;
}

export function EditorArea({
  activeDoc,
  editor,
  isReadOnly,
  loadingDoc,
  titleInput,
  onTitleChange,
  onTitleBlur,
  presetOpen,
  setPresetOpen,
  applyPreset,
  grammarEnabled,
  setGrammarEnabled,
  liveWordCount,
  saveStatus,
  coachOpen,
  onShareClick,
  onCoachToggle,
  onNewDoc,
}: EditorAreaProps) {
  if (!activeDoc) {
    return (
      <div
        style={{
          flex: 1,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 40,
          ...notebookBgStyle,
        }}
      >
        <div
          style={{
            ...graphCardStyle,
            padding: '32px 40px',
            textAlign: 'center',
            maxWidth: 400,
            boxShadow: '3px 4px 12px rgba(0,0,0,0.1)',
          }}
        >
          <span
            className="material-symbols-outlined"
            style={{
              fontSize: 40,
              color: C.inkLight,
              opacity: 0.4,
              display: 'block',
              marginBottom: 12,
            }}
          >
            edit_note
          </span>
          <p className="retro-heading" style={{ fontSize: 20, marginBottom: 8 }}>
            Start writing
          </p>
          <p className="retro-label" style={{ fontSize: 13, marginBottom: 20, lineHeight: 1.5 }}>
            Create a new document or select one from the list. Share with teammates to collaborate
            in real time.
          </p>
          <button
            onClick={onNewDoc}
            className="sticky-wiggle"
            style={{
              padding: '10px 24px',
              backgroundColor: C.stickyYellow,
              color: 'var(--retro-on-sticky-yellow)',
              border: 'none',
              borderRadius: 3,
              boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 14,
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            + New Document
          </button>
        </div>
      </div>
    );
  }

  return (
    <>
      <EditorToolbar
        editor={editor}
        isReadOnly={isReadOnly}
        presetOpen={presetOpen}
        setPresetOpen={setPresetOpen}
        applyPreset={applyPreset}
        grammarEnabled={grammarEnabled}
        setGrammarEnabled={setGrammarEnabled}
        activeDoc={activeDoc}
        saveStatus={saveStatus}
        coachOpen={coachOpen}
        onShareClick={onShareClick}
        onCoachToggle={onCoachToggle}
      />

      <div style={{ padding: '16px 24px 0 72px', backgroundColor: 'var(--retro-cream)' }}>
        <input
          value={titleInput}
          onChange={(e) => onTitleChange(e.target.value)}
          onBlur={onTitleBlur}
          onKeyDown={(e) => {
            if (e.key === 'Enter') e.currentTarget.blur();
          }}
          placeholder="Untitled"
          readOnly={isReadOnly}
          style={{
            width: '100%',
            border: 'none',
            outline: 'none',
            backgroundColor: 'transparent',
            fontFamily: "'Kalam', cursive",
            fontWeight: 700,
            fontSize: 26,
            color: C.ink,
            padding: 0,
            marginBottom: 4,
          }}
        />
        <p className="retro-label" style={{ fontSize: 11, opacity: 0.5 }}>
          {liveWordCount ?? activeDoc.wordCount} words
        </p>
      </div>

      <div
        style={{
          ...notebookBgStyle,
          // Shift the ruled-paper pattern down by 10px so each rule lands
          // on a text baseline. With padding-top:16 + lineHeight:32 +
          // baseline at ~78% of line-height (≈25px from top of line), the
          // first baseline sits at y=41 from element top. Original rule
          // was at y=31, so +10px shifts it onto the baseline. Subsequent
          // baselines/rules then repeat in lockstep at 32px intervals.
          // The red margin gradient is vertical so this Y offset doesn't
          // affect its position.
          backgroundPosition: '0 10px',
          flex: 1,
          overflowY: 'auto',
          padding: '16px 24px 48px 72px',
        }}
      >
        {loadingDoc ? (
          <div className="skeleton" style={{ height: 200, borderRadius: 3 }} />
        ) : (
          <EditorContent
            editor={editor}
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 15,
              color: C.ink,
              lineHeight: '32px',
              minHeight: 300,
              outline: 'none',
            }}
          />
        )}
      </div>
    </>
  );
}
