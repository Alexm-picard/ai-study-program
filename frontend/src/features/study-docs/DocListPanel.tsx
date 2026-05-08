import type { EditorDoc, EditorDocSummary } from '../../types';
import { C, DocListItem } from './index';

interface DocListPanelProps {
  loadingDocs: boolean;
  docs: EditorDocSummary[];
  activeDoc: EditorDoc | null;
  onNewDoc: () => void;
  onSelect: (docId: string) => void;
  onDelete: (docId: string) => void;
}

export function DocListPanel({
  loadingDocs,
  docs,
  activeDoc,
  onNewDoc,
  onSelect,
  onDelete,
}: DocListPanelProps) {
  return (
    <div
      style={{
        width: 220,
        flexShrink: 0,
        borderRight: `1px solid ${C.borderColor}`,
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
      }}
    >
      <div style={{ padding: '12px 12px 8px', borderBottom: `1px solid ${C.borderColor}` }}>
        <p className="retro-heading" style={{ fontSize: 16, marginBottom: 8 }}>
          StudyDocs
        </p>
        <button
          onClick={onNewDoc}
          className="sticky-wiggle"
          style={{
            width: '100%',
            padding: '7px 12px',
            backgroundColor: C.stickyYellow,
            color: 'var(--retro-on-sticky-yellow)',
            border: 'none',
            borderRadius: 3,
            boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
            fontFamily: "'Patrick Hand', cursive",
            fontSize: 13,
            fontWeight: 700,
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            gap: 6,
          }}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            add
          </span>
          New Doc
        </button>
      </div>
      <div style={{ flex: 1, overflowY: 'auto', padding: '8px 10px' }}>
        {loadingDocs ? (
          [1, 2, 3].map((i) => (
            <div
              key={i}
              className="skeleton"
              style={{ height: 52, marginBottom: 6, borderRadius: 3 }}
            />
          ))
        ) : docs.length === 0 ? (
          <p
            className="retro-label"
            style={{ fontSize: 12, textAlign: 'center', marginTop: 24, opacity: 0.6 }}
          >
            No documents yet.
          </p>
        ) : (
          docs.map((doc) => (
            <DocListItem
              key={doc.docId}
              doc={doc}
              active={activeDoc?.docId === doc.docId}
              onSelect={() => onSelect(doc.docId)}
              onDelete={() => onDelete(doc.docId)}
            />
          ))
        )}
      </div>
    </div>
  );
}
