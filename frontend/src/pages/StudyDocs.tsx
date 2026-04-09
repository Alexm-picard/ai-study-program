import { useState, useEffect, useRef, useCallback } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { useEditor, EditorContent } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Collaboration from '@tiptap/extension-collaboration';
import CollaborationCursor from '@tiptap/extension-collaboration-cursor';
import Mathematics from '@tiptap/extension-mathematics';
import * as Y from 'yjs';
import { WebsocketProvider } from 'y-websocket';
import 'katex/dist/katex.min.css';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import type { EditorDoc, EditorDocSummary, CoachTurn, DocCollaborator } from '../types';

// ── Design tokens ─────────────────────────────────────────────────────────────

const C = {
  cream: '#faf9f0',
  ink: '#1c1410',
  inkLight: '#3d2c22',
  navy: '#1a3a5c',
  marker: '#c0392b',
  stickyYellow: '#fef08a',
  stickyPink: '#fda4af',
  stickyBlue: '#bae6fd',
  chalkBg: '#1e3320',
  graphBg: '#f8f7ee',
  graphLine: 'rgba(99,102,241,0.12)',
  borderColor: '#e0d9c8',
  ruleLine: 'rgba(147,197,253,0.4)',
  ruleMargin: 'rgba(239,68,68,0.35)',
};

// Cursor colors for collaborators
const CURSOR_COLORS = ['#c0392b', '#2980b9', '#27ae60', '#8e44ad', '#e67e22', '#16a085'];

// ── Format presets ────────────────────────────────────────────────────────────

type FormatPreset = { label: string; icon: string; content: Record<string, unknown> };

const FORMAT_PRESETS: FormatPreset[] = [
  {
    label: 'APA Paper',
    icon: 'article',
    content: {
      type: 'doc',
      content: [
        { type: 'heading', attrs: { level: 1 }, content: [{ type: 'text', text: 'Title' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Author Name\nInstitution\nCourse\nDate' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Abstract' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Write a 150–250 word summary of your paper here.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Introduction' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Introduce your topic and thesis statement.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Methods' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Describe your research methods.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Results' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Report your findings.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Discussion' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Interpret your results.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'References' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'List your references in APA format.' }] },
      ],
    },
  },
  {
    label: 'Lab Report',
    icon: 'science',
    content: {
      type: 'doc',
      content: [
        { type: 'heading', attrs: { level: 1 }, content: [{ type: 'text', text: 'Lab Report Title' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Name | Partner | Date | Course' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Objective' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'State the purpose of the experiment.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Materials' }] },
        { type: 'bulletList', content: [{ type: 'listItem', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'List materials here' }] }] }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Procedure' }] },
        { type: 'orderedList', content: [{ type: 'listItem', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Step 1' }] }] }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Data & Observations' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Record your raw data here.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Analysis' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Show calculations. Use $$ ... $$ for equations.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Conclusion' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Summarise findings and sources of error.' }] },
      ],
    },
  },
  {
    label: 'Study Notes',
    icon: 'menu_book',
    content: {
      type: 'doc',
      content: [
        { type: 'heading', attrs: { level: 1 }, content: [{ type: 'text', text: 'Topic' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Date | Course | Lecturer' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Key Concepts' }] },
        { type: 'bulletList', content: [{ type: 'listItem', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Concept 1' }] }] }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Notes' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'Write your notes here.' }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Questions to Follow Up' }] },
        { type: 'bulletList', content: [{ type: 'listItem', content: [{ type: 'paragraph', content: [{ type: 'text', text: '?' }] }] }] },
        { type: 'heading', attrs: { level: 2 }, content: [{ type: 'text', text: 'Summary' }] },
        { type: 'paragraph', content: [{ type: 'text', text: 'One-paragraph summary.' }] },
      ],
    },
  },
];

const notebookBgStyle: React.CSSProperties = {
  backgroundColor: C.cream,
  backgroundImage: [
    `repeating-linear-gradient(to bottom, transparent, transparent 31px, ${C.ruleLine} 31px, ${C.ruleLine} 32px)`,
    `linear-gradient(to right, transparent 51px, ${C.ruleMargin} 51px, ${C.ruleMargin} 53px, transparent 53px)`,
  ].join(', '),
};

const graphCardStyle: React.CSSProperties = {
  backgroundColor: C.graphBg,
  backgroundImage: [
    `repeating-linear-gradient(to right, ${C.graphLine}, ${C.graphLine} 1px, transparent 1px, transparent 24px)`,
    `repeating-linear-gradient(to bottom, ${C.graphLine}, ${C.graphLine} 1px, transparent 1px, transparent 24px)`,
  ].join(', '),
  border: `1px solid ${C.borderColor}`,
  borderRadius: 3,
};

// ── Helpers ───────────────────────────────────────────────────────────────────

function timeAgo(dateStr: string): string {
  const parsed = new Date(dateStr.endsWith('Z') ? dateStr : dateStr + 'Z');
  const diff = Math.max(0, Date.now() - parsed.getTime());
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return 'Yesterday';
  return `${days} days ago`;
}

function countWords(text: string): number {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

function debounce<T extends (...args: Parameters<T>) => void>(fn: T, ms: number) {
  let timer: ReturnType<typeof setTimeout>;
  return (...args: Parameters<T>) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

// ── Sub-components ────────────────────────────────────────────────────────────

// ── SMILES renderer ───────────────────────────────────────────────────────────
// Lazily loads smiles-drawer and renders a SMILES string into an SVG canvas.

function SmilesBlock({ smiles }: { smiles: string }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    let cancelled = false;
    import('smiles-drawer').then((mod) => {
      if (cancelled || !canvasRef.current) return;
      const SmilesDrawer = mod.default ?? mod;
      const drawer = new SmilesDrawer.Drawer({ width: 280, height: 200, bondThickness: 1.2 });
      SmilesDrawer.parse(
        smiles,
        (tree: unknown) => {
          if (!cancelled && canvasRef.current) {
            drawer.draw(tree, canvasRef.current, 'light', false);
          }
        },
        () => { /* parse error — show raw string */ },
      );
    });
    return () => { cancelled = true; };
  }, [smiles]);

  return (
    <div style={{ ...graphCardStyle, display: 'inline-block', padding: 8, margin: '6px 0' }}>
      <canvas ref={canvasRef} width={280} height={200} />
    </div>
  );
}

// ── Coach message renderer ────────────────────────────────────────────────────
// Parses coach reply text and renders ```smiles blocks as SmilesBlock.

function CoachMessageContent({ text }: { text: string }) {
  const parts: React.ReactNode[] = [];
  const smilesRegex = /```smiles\n([\s\S]*?)```/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let key = 0;

  while ((m = smilesRegex.exec(text)) !== null) {
    if (m.index > last) {
      parts.push(<span key={key++} style={{ whiteSpace: 'pre-wrap' }}>{text.slice(last, m.index)}</span>);
    }
    parts.push(<SmilesBlock key={key++} smiles={m[1].trim()} />);
    last = m.index + m[0].length;
  }
  if (last < text.length) {
    parts.push(<span key={key++} style={{ whiteSpace: 'pre-wrap' }}>{text.slice(last)}</span>);
  }
  return <>{parts}</>;
}

// ── Sapling grammar hook ──────────────────────────────────────────────────────

function useSaplingGrammar(editorEl: HTMLElement | null, enabled: boolean) {
  useEffect(() => {
    if (!enabled || !editorEl) return;
    const apiKey = import.meta.env.VITE_SAPLING_API_KEY as string | undefined;
    if (!apiKey) return;

    let saplingRef: { unobserve: (el: HTMLElement) => void } | null = null;
    let destroyed = false;

    import('@saplingai/sapling-js/observer').then((mod) => {
      if (destroyed || !editorEl) return;
      const { Sapling } = mod as { Sapling: { init: (s: { key: string }) => void; observe: (el: HTMLElement) => void; unobserve: (el: HTMLElement) => void } };
      Sapling.init({ key: apiKey });
      Sapling.observe(editorEl);
      saplingRef = Sapling;
    });

    return () => {
      destroyed = true;
      if (saplingRef && editorEl) saplingRef.unobserve(editorEl);
    };
  }, [editorEl, enabled]);
}

function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 px-2 py-3">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="w-2 h-2 rounded-full animate-bounce"
          style={{ backgroundColor: C.inkLight, opacity: 0.4, animationDelay: `${i * 0.15}s` }}
        />
      ))}
    </div>
  );
}

function ToolbarBtn({
  icon, title, active, onClick, disabled,
}: {
  icon: string; title: string; active?: boolean; onClick: () => void; disabled?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      title={title}
      style={{
        padding: '4px 8px',
        borderRadius: 3,
        border: active ? `1px solid ${C.navy}` : `1px solid transparent`,
        backgroundColor: active ? `rgba(26,58,92,0.1)` : 'transparent',
        color: disabled ? C.inkLight + '55' : active ? C.navy : C.inkLight,
        cursor: disabled ? 'not-allowed' : 'pointer',
        display: 'flex',
        alignItems: 'center',
      }}
    >
      <span className="material-symbols-outlined" style={{ fontSize: 16 }}>{icon}</span>
    </button>
  );
}

function DocListItem({
  doc, active, onSelect, onDelete,
}: {
  doc: EditorDocSummary; active: boolean; onSelect: () => void; onDelete: () => void;
}) {
  return (
    <div
      onClick={onSelect}
      className="sticky-wiggle"
      style={{
        ...graphCardStyle,
        padding: '10px 12px',
        marginBottom: 6,
        cursor: 'pointer',
        backgroundColor: active ? 'rgba(26,58,92,0.07)' : C.graphBg,
        borderColor: active ? C.navy : C.borderColor,
        borderLeft: active ? `3px solid ${C.navy}` : `3px solid transparent`,
        transition: 'border-color 150ms ease, background-color 150ms ease',
        position: 'relative',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 2 }}>
        {doc.myPermission !== 'owner' && (
          <span
            className="material-symbols-outlined"
            title={`Shared — ${doc.myPermission}`}
            style={{ fontSize: 12, color: C.navy, opacity: 0.6 }}
          >
            group
          </span>
        )}
        <p
          style={{
            fontFamily: "'Kalam', cursive",
            fontWeight: 700,
            fontSize: 13,
            color: active ? C.navy : C.ink,
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            flex: 1,
            paddingRight: 16,
          }}
        >
          {doc.title || 'Untitled'}
        </p>
      </div>
      <p style={{ fontFamily: "'Patrick Hand', cursive", fontSize: 11, color: C.inkLight }}>
        {doc.wordCount} words · {timeAgo(doc.updatedAt)}
        {doc.myPermission !== 'owner' && (
          <span style={{ color: C.navy, opacity: 0.7, marginLeft: 4 }}>· {doc.myPermission}</span>
        )}
      </p>
      {doc.myPermission === 'owner' && (
        <button
          onClick={(e) => { e.stopPropagation(); onDelete(); }}
          title="Delete"
          style={{
            position: 'absolute', top: 6, right: 6,
            border: 'none', background: 'transparent', cursor: 'pointer',
            color: C.inkLight, opacity: 0.4, padding: 2, display: 'flex', alignItems: 'center',
          }}
          onMouseEnter={(e) => (e.currentTarget.style.opacity = '1')}
          onMouseLeave={(e) => (e.currentTarget.style.opacity = '0.4')}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 14 }}>delete</span>
        </button>
      )}
    </div>
  );
}

// ── Share panel ───────────────────────────────────────────────────────────────

function SharePanel({
  doc,
  onClose,
  onDocUpdated,
}: {
  doc: EditorDoc;
  onClose: () => void;
  onDocUpdated: (doc: EditorDoc) => void;
}) {
  const [inviteEmail, setInviteEmail] = useState('');
  const [invitePerm, setInvitePerm] = useState<'editor' | 'viewer'>('editor');
  const [inviting, setInviting] = useState(false);
  const [inviteError, setInviteError] = useState('');
  const [shareToken, setShareToken] = useState(doc.shareToken ?? '');
  const [generatingLink, setGeneratingLink] = useState(false);
  const [copied, setCopied] = useState(false);

  const isOwner = doc.myPermission === 'owner';
  const shareUrl = shareToken
    ? `${window.location.origin}/docs/shared/${shareToken}`
    : '';

  const handleInvite = async () => {
    if (!inviteEmail.trim()) return;
    setInviting(true);
    setInviteError('');
    try {
      const updated = await api.inviteCollaborator(doc.docId, inviteEmail.trim(), invitePerm);
      onDocUpdated(updated);
      setInviteEmail('');
    } catch (e: unknown) {
      const msg = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setInviteError(msg || 'Failed to invite collaborator');
    } finally {
      setInviting(false);
    }
  };

  const handleGenerateLink = async () => {
    setGeneratingLink(true);
    try {
      const res = await api.generateShareLink(doc.docId);
      setShareToken(res.shareToken);
    } finally {
      setGeneratingLink(false);
    }
  };

  const handleRevokeLink = async () => {
    await api.revokeShareLink(doc.docId);
    setShareToken('');
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(shareUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleRemove = async (collab: DocCollaborator) => {
    const updated = await api.removeCollaborator(doc.docId, collab.userId);
    onDocUpdated(updated as unknown as EditorDoc);
  };

  const handlePermChange = async (collab: DocCollaborator, perm: 'editor' | 'viewer') => {
    const updated = await api.updateCollaboratorPermission(doc.docId, collab.userId, perm);
    onDocUpdated(updated);
  };

  return (
    <div
      style={{
        position: 'fixed', inset: 0, backgroundColor: 'rgba(0,0,0,0.35)',
        zIndex: 200, display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          ...graphCardStyle,
          width: 440,
          maxHeight: '80vh',
          overflowY: 'auto',
          padding: 24,
          boxShadow: '4px 6px 20px rgba(0,0,0,0.18)',
          position: 'relative',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
          <p className="retro-heading" style={{ fontSize: 18 }}>Share "{doc.title}"</p>
          <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: C.inkLight }}>
            <span className="material-symbols-outlined" style={{ fontSize: 18 }}>close</span>
          </button>
        </div>

        {/* Invite by email (owner only) */}
        {isOwner && (
          <div style={{ marginBottom: 20 }}>
            <p className="retro-label" style={{ fontSize: 12, marginBottom: 8 }}>Invite by email</p>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') handleInvite(); }}
                placeholder="friend@example.com"
                style={{
                  flex: 1, padding: '7px 10px',
                  fontFamily: "'Patrick Hand', cursive", fontSize: 13,
                  backgroundColor: C.cream, border: `1px solid ${C.borderColor}`,
                  borderRadius: 3, outline: 'none', color: C.ink,
                }}
              />
              <select
                value={invitePerm}
                onChange={(e) => setInvitePerm(e.target.value as 'editor' | 'viewer')}
                style={{
                  padding: '7px 8px', borderRadius: 3,
                  border: `1px solid ${C.borderColor}`, backgroundColor: C.cream,
                  fontFamily: "'Patrick Hand', cursive", fontSize: 13, color: C.ink,
                }}
              >
                <option value="editor">Editor</option>
                <option value="viewer">Viewer</option>
              </select>
              <button
                onClick={handleInvite}
                disabled={inviting || !inviteEmail.trim()}
                style={{
                  padding: '7px 14px', backgroundColor: C.navy, color: '#fff',
                  border: 'none', borderRadius: 3, fontFamily: "'Patrick Hand', cursive",
                  fontSize: 13, fontWeight: 700, cursor: inviting ? 'wait' : 'pointer',
                  opacity: !inviteEmail.trim() ? 0.5 : 1,
                }}
              >
                {inviting ? '…' : 'Invite'}
              </button>
            </div>
            {inviteError && (
              <p style={{ color: C.marker, fontFamily: "'Patrick Hand', cursive", fontSize: 12, marginTop: 4 }}>
                {inviteError}
              </p>
            )}
          </div>
        )}

        {/* Current collaborators */}
        {doc.collaborators.length > 0 && (
          <div style={{ marginBottom: 20 }}>
            <p className="retro-label" style={{ fontSize: 12, marginBottom: 8 }}>People with access</p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {doc.collaborators.map((c) => (
                <div
                  key={c.collaboratorId}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 10,
                    padding: '8px 10px', backgroundColor: C.cream,
                    border: `1px solid ${C.borderColor}`, borderRadius: 3,
                  }}
                >
                  <div
                    style={{
                      width: 30, height: 30, borderRadius: '50%',
                      backgroundColor: C.stickyBlue,
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      fontFamily: "'Kalam', cursive", fontWeight: 700, fontSize: 13, color: C.navy,
                      flexShrink: 0,
                    }}
                  >
                    {c.email[0].toUpperCase()}
                  </div>
                  <span style={{ flex: 1, fontFamily: "'Patrick Hand', cursive", fontSize: 13, color: C.ink, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {c.email}
                  </span>
                  {isOwner ? (
                    <>
                      <select
                        value={c.permission}
                        onChange={(e) => handlePermChange(c, e.target.value as 'editor' | 'viewer')}
                        style={{
                          padding: '3px 6px', borderRadius: 3,
                          border: `1px solid ${C.borderColor}`, backgroundColor: C.cream,
                          fontFamily: "'Patrick Hand', cursive", fontSize: 12, color: C.ink,
                        }}
                      >
                        <option value="editor">Editor</option>
                        <option value="viewer">Viewer</option>
                      </select>
                      <button
                        onClick={() => handleRemove(c)}
                        title="Remove"
                        style={{ background: 'none', border: 'none', cursor: 'pointer', color: C.marker, opacity: 0.6, padding: 2, display: 'flex', alignItems: 'center' }}
                      >
                        <span className="material-symbols-outlined" style={{ fontSize: 16 }}>person_remove</span>
                      </button>
                    </>
                  ) : (
                    <span style={{ fontFamily: "'Patrick Hand', cursive", fontSize: 12, color: C.inkLight, opacity: 0.7 }}>
                      {c.permission}
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Share link (owner only) */}
        {isOwner && (
          <div>
            <p className="retro-label" style={{ fontSize: 12, marginBottom: 8 }}>Share link (anyone can view)</p>
            {shareToken ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input
                    readOnly
                    value={shareUrl}
                    style={{
                      flex: 1, padding: '7px 10px',
                      fontFamily: "'Patrick Hand', cursive", fontSize: 12,
                      backgroundColor: C.cream, border: `1px solid ${C.borderColor}`,
                      borderRadius: 3, color: C.inkLight,
                    }}
                  />
                  <button
                    onClick={handleCopy}
                    style={{
                      padding: '7px 12px', backgroundColor: copied ? '#27ae60' : C.stickyYellow,
                      color: C.ink, border: 'none', borderRadius: 3,
                      fontFamily: "'Patrick Hand', cursive", fontSize: 12, fontWeight: 700, cursor: 'pointer',
                      transition: 'background-color 200ms ease',
                    }}
                  >
                    {copied ? 'Copied!' : 'Copy'}
                  </button>
                </div>
                <button
                  onClick={handleRevokeLink}
                  style={{
                    background: 'none', border: 'none', cursor: 'pointer',
                    fontFamily: "'Patrick Hand', cursive", fontSize: 11,
                    color: C.marker, textDecoration: 'underline', textAlign: 'left', padding: 0,
                  }}
                >
                  Revoke link
                </button>
              </div>
            ) : (
              <button
                onClick={handleGenerateLink}
                disabled={generatingLink}
                style={{
                  padding: '7px 16px', backgroundColor: C.stickyBlue, color: C.ink,
                  border: 'none', borderRadius: 3, boxShadow: '1px 2px 0 rgba(0,0,0,0.1)',
                  fontFamily: "'Patrick Hand', cursive", fontSize: 13, fontWeight: 700, cursor: 'pointer',
                }}
              >
                {generatingLink ? 'Generating…' : '+ Generate share link'}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

export const StudyDocs = () => {
  const { docId: routeDocId } = useParams<{ docId?: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user, getToken } = useAuth();

  const [docs, setDocs] = useState<EditorDocSummary[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);

  const [activeDoc, setActiveDoc] = useState<EditorDoc | null>(null);
  const [loadingDoc, setLoadingDoc] = useState(false);
  const [saveStatus, setSaveStatus] = useState<'saved' | 'saving' | 'unsaved'>('saved');
  const [titleInput, setTitleInput] = useState('');

  const [shareOpen, setShareOpen] = useState(false);

  const [coachOpen, setCoachOpen] = useState(false);
  const [coachHistory, setCoachHistory] = useState<CoachTurn[]>([]);
  const [coachInput, setCoachInput] = useState('');
  const [coachLoading, setCoachLoading] = useState(false);
  const coachEndRef = useRef<HTMLDivElement>(null);
  const streamAbortRef = useRef<AbortController | null>(null);

  // Grammar
  const [grammarEnabled, setGrammarEnabled] = useState(false);
  const editorElRef = useRef<HTMLDivElement>(null);

  // Format preset dropdown
  const [presetOpen, setPresetOpen] = useState(false);

  // Yjs / collaboration
  const ydocRef = useRef<Y.Doc | null>(null);
  const providerRef = useRef<WebsocketProvider | null>(null);

  // ── Handle share-token route  /docs/shared/:token ─────────────────────────
  const shareToken = searchParams.get('token');
  useEffect(() => {
    if (!shareToken) return;
    api.getDocByShareToken(shareToken).then((doc) => {
      navigate(`/docs/${doc.docId}`, { replace: true });
    }).catch(() => navigate('/docs'));
  }, [shareToken, navigate]);

  // ── Load doc list ──────────────────────────────────────────────────────────
  useEffect(() => {
    api.listEditorDocs()
      .then(setDocs)
      .catch(() => {})
      .finally(() => setLoadingDocs(false));
  }, []);

  // ── Destroy previous Yjs provider when doc changes ────────────────────────
  const destroyProvider = useCallback(() => {
    if (providerRef.current) {
      providerRef.current.destroy();
      providerRef.current = null;
    }
    if (ydocRef.current) {
      ydocRef.current.destroy();
      ydocRef.current = null;
    }
  }, []);

  // ── Load doc + set up Yjs when route changes ──────────────────────────────
  useEffect(() => {
    if (!routeDocId) {
      setActiveDoc(null);
      destroyProvider();
      return;
    }
    setLoadingDoc(true);
    destroyProvider();

    api.getEditorDoc(routeDocId).then(async (doc) => {
      setActiveDoc(doc);
      setTitleInput(doc.title);
      setCoachHistory([]);

      // Set up Yjs document + WebSocket provider
      const ydoc = new Y.Doc();
      ydocRef.current = ydoc;

      const token = await getToken();
      if (token) {
        const wsUrl = api.getCollabWsUrl(doc.docId, token);
        const provider = new WebsocketProvider(wsUrl, doc.docId, ydoc, {
          connect: true,
          // Pass empty params — token is already in the URL
          params: {},
        });
        providerRef.current = provider;

        // Set local user awareness
        const colorIdx = Math.abs(
          (user?.firstName ?? 'A').charCodeAt(0)
        ) % CURSOR_COLORS.length;
        provider.awareness.setLocalStateField('user', {
          name: user?.firstName ?? 'Anonymous',
          color: CURSOR_COLORS[colorIdx],
        });
      }
    })
      .catch(() => navigate('/docs'))
      .finally(() => setLoadingDoc(false));

    return destroyProvider;
  }, [routeDocId, navigate, destroyProvider, getToken, user?.firstName]);

  // ── Tiptap editor ──────────────────────────────────────────────────────────
  const isReadOnly = activeDoc?.myPermission === 'viewer';

  const editor = useEditor(
    {
      extensions: [
        StarterKit.configure({ undoRedo: false }), // undo/redo is handled by Yjs
        Mathematics, // KaTeX inline ($...$) and display ($$...$$) math
        ...(ydocRef.current
          ? [
              Collaboration.configure({ document: ydocRef.current }),
              ...(providerRef.current
                ? [CollaborationCursor.configure({ provider: providerRef.current })]
                : []),
            ]
          : []),
      ],
      editable: !isReadOnly,
      onUpdate: ({ editor: ed }) => {
        setSaveStatus('unsaved');
        debouncedSave(ed.getText(), ed.getJSON());
      },
    },
    // Re-create editor when doc or Yjs provider changes
    [routeDocId, ydocRef.current, providerRef.current, isReadOnly],
  );

  // Sapling grammar check — attach after editor mounts
  useSaplingGrammar(
    editor?.view.dom as HTMLElement | null,
    grammarEnabled && !isReadOnly,
  );

  // ── Auto-save ──────────────────────────────────────────────────────────────
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const debouncedSave = useCallback(
    debounce((text: string, json: Record<string, unknown>) => {
      if (!activeDoc || isReadOnly) return;
      setSaveStatus('saving');
      api.saveEditorDoc(activeDoc.docId, {
        contentJson: json,
        contentText: text,
        wordCount: countWords(text),
      })
        .then((saved) => {
          setActiveDoc(saved);
          setDocs((prev) =>
            prev.map((d) =>
              d.docId === saved.docId
                ? { docId: saved.docId, title: saved.title, wordCount: saved.wordCount, updatedAt: saved.updatedAt, ownerUserId: saved.ownerUserId, myPermission: saved.myPermission }
                : d
            )
          );
          setSaveStatus('saved');
        })
        .catch(() => setSaveStatus('unsaved'));
    }, 1500),
    [activeDoc?.docId, isReadOnly], // eslint-disable-line react-hooks/exhaustive-deps
  );

  // ── Title save ────────────────────────────────────────────────────────────
  const handleTitleBlur = () => {
    if (!activeDoc || isReadOnly || titleInput === activeDoc.title) return;
    api.saveEditorDoc(activeDoc.docId, { title: titleInput }).then((saved) => {
      setActiveDoc(saved);
      setDocs((prev) => prev.map((d) => d.docId === saved.docId ? { ...d, title: saved.title } : d));
    });
  };

  // ── Create / delete ───────────────────────────────────────────────────────
  const handleNewDoc = async () => {
    const doc = await api.createEditorDoc('Untitled');
    setDocs((prev) => [{ docId: doc.docId, title: doc.title, wordCount: 0, updatedAt: doc.updatedAt, ownerUserId: doc.ownerUserId, myPermission: 'owner' }, ...prev]);
    navigate(`/docs/${doc.docId}`);
  };

  const handleDeleteDoc = async (docId: string) => {
    await api.deleteEditorDoc(docId);
    setDocs((prev) => prev.filter((d) => d.docId !== docId));
    if (activeDoc?.docId === docId) { setActiveDoc(null); navigate('/docs'); }
  };

  // ── Format preset ─────────────────────────────────────────────────────────
  const applyPreset = async (preset: FormatPreset) => {
    if (!activeDoc || isReadOnly) return;
    setPresetOpen(false);
    // Set content via the editor (triggers auto-save)
    editor?.commands.setContent(preset.content as Parameters<typeof editor.commands.setContent>[0]);
    const text = editor?.getText() ?? '';
    const json = editor?.getJSON() ?? {};
    setSaveStatus('saving');
    try {
      const saved = await api.saveEditorDoc(activeDoc.docId, {
        contentJson: json,
        contentText: text,
        wordCount: countWords(text),
      });
      setActiveDoc(saved);
    } catch { /* auto-save will retry */ }
    setSaveStatus('saved');
  };

  // ── Coach ─────────────────────────────────────────────────────────────────
  const sendCoachMessage = () => {
    if (!coachInput.trim() || !activeDoc || coachLoading) return;

    // Cancel any in-flight stream
    streamAbortRef.current?.abort();

    const userMsg: CoachTurn = { role: 'user', content: coachInput.trim() };
    const historySnapshot = [...coachHistory];
    const newHistory = [...historySnapshot, userMsg];
    setCoachHistory(newHistory);
    setCoachInput('');
    setCoachLoading(true);

    const selection = editor?.state.selection
      ? editor.state.doc.textBetween(editor.state.selection.from, editor.state.selection.to, ' ') || undefined
      : undefined;

    // Append a streaming assistant message
    let assistantText = '';
    setCoachHistory([...newHistory, { role: 'assistant', content: '' }]);

    const ctrl = api.streamCoachMessage(
      activeDoc.docId,
      { message: userMsg.content, selection, conversationHistory: historySnapshot },
      (token) => {
        assistantText += token;
        setCoachHistory((prev) => {
          const copy = [...prev];
          copy[copy.length - 1] = { role: 'assistant', content: assistantText };
          return copy;
        });
      },
      () => {
        setCoachLoading(false);
        streamAbortRef.current = null;
      },
      (_err) => {
        setCoachHistory((prev) => {
          const copy = [...prev];
          copy[copy.length - 1] = { role: 'assistant', content: '⚠️ Coach unavailable right now.' };
          return copy;
        });
        setCoachLoading(false);
        streamAbortRef.current = null;
      },
    );
    streamAbortRef.current = ctrl;
  };

  useEffect(() => {
    coachEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [coachHistory, coachLoading]);

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <Layout>
      {shareOpen && activeDoc && (
        <SharePanel
          doc={activeDoc}
          onClose={() => setShareOpen(false)}
          onDocUpdated={(updated) => setActiveDoc(updated)}
        />
      )}

      <div style={{ display: 'flex', gap: 0, height: 'calc(100vh - 112px)', overflow: 'hidden' }}>

        {/* ── Doc list ──────────────────────────────────────────────────── */}
        <div style={{ width: 220, flexShrink: 0, borderRight: `1px solid ${C.borderColor}`, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          <div style={{ padding: '12px 12px 8px', borderBottom: `1px solid ${C.borderColor}` }}>
            <p className="retro-heading" style={{ fontSize: 16, marginBottom: 8 }}>StudyDocs</p>
            <button
              onClick={handleNewDoc}
              className="sticky-wiggle"
              style={{
                width: '100%', padding: '7px 12px',
                backgroundColor: C.stickyYellow, color: C.ink,
                border: 'none', borderRadius: 3, boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
                fontFamily: "'Patrick Hand', cursive", fontSize: 13, fontWeight: 700,
                cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6,
              }}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>add</span>
              New Doc
            </button>
          </div>
          <div style={{ flex: 1, overflowY: 'auto', padding: '8px 10px' }}>
            {loadingDocs ? (
              [1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 52, marginBottom: 6, borderRadius: 3 }} />)
            ) : docs.length === 0 ? (
              <p className="retro-label" style={{ fontSize: 12, textAlign: 'center', marginTop: 24, opacity: 0.6 }}>No documents yet.</p>
            ) : (
              docs.map((doc) => (
                <DocListItem
                  key={doc.docId}
                  doc={doc}
                  active={activeDoc?.docId === doc.docId}
                  onSelect={() => navigate(`/docs/${doc.docId}`)}
                  onDelete={() => handleDeleteDoc(doc.docId)}
                />
              ))
            )}
          </div>
        </div>

        {/* ── Editor ────────────────────────────────────────────────────── */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', minWidth: 0 }}>
          {activeDoc ? (
            <>
              {/* Toolbar */}
              <div style={{
                display: 'flex', alignItems: 'center', gap: 2,
                padding: '6px 12px', borderBottom: `1px solid ${C.borderColor}`,
                backgroundColor: C.cream, flexWrap: 'wrap',
              }}>
                {!isReadOnly && (
                  <>
                    <ToolbarBtn icon="format_bold" title="Bold" active={editor?.isActive('bold')} onClick={() => editor?.chain().focus().toggleBold().run()} disabled={!editor} />
                    <ToolbarBtn icon="format_italic" title="Italic" active={editor?.isActive('italic')} onClick={() => editor?.chain().focus().toggleItalic().run()} disabled={!editor} />
                    <ToolbarBtn icon="format_strikethrough" title="Strikethrough" active={editor?.isActive('strike')} onClick={() => editor?.chain().focus().toggleStrike().run()} disabled={!editor} />
                    <div style={{ width: 1, height: 20, backgroundColor: C.borderColor, margin: '0 4px' }} />
                    <ToolbarBtn icon="format_h1" title="H1" active={editor?.isActive('heading', { level: 1 })} onClick={() => editor?.chain().focus().toggleHeading({ level: 1 }).run()} disabled={!editor} />
                    <ToolbarBtn icon="format_h2" title="H2" active={editor?.isActive('heading', { level: 2 })} onClick={() => editor?.chain().focus().toggleHeading({ level: 2 }).run()} disabled={!editor} />
                    <ToolbarBtn icon="format_h3" title="H3" active={editor?.isActive('heading', { level: 3 })} onClick={() => editor?.chain().focus().toggleHeading({ level: 3 }).run()} disabled={!editor} />
                    <div style={{ width: 1, height: 20, backgroundColor: C.borderColor, margin: '0 4px' }} />
                    <ToolbarBtn icon="format_list_bulleted" title="Bullet list" active={editor?.isActive('bulletList')} onClick={() => editor?.chain().focus().toggleBulletList().run()} disabled={!editor} />
                    <ToolbarBtn icon="format_list_numbered" title="Ordered list" active={editor?.isActive('orderedList')} onClick={() => editor?.chain().focus().toggleOrderedList().run()} disabled={!editor} />
                    <ToolbarBtn icon="format_quote" title="Blockquote" active={editor?.isActive('blockquote')} onClick={() => editor?.chain().focus().toggleBlockquote().run()} disabled={!editor} />
                    <ToolbarBtn icon="code" title="Code block" active={editor?.isActive('codeBlock')} onClick={() => editor?.chain().focus().toggleCodeBlock().run()} disabled={!editor} />
                    <div style={{ width: 1, height: 20, backgroundColor: C.borderColor, margin: '0 4px' }} />
                    <ToolbarBtn icon="undo" title="Undo" onClick={() => editor?.chain().focus().undo().run()} disabled={!editor?.can().undo()} />
                    <ToolbarBtn icon="redo" title="Redo" onClick={() => editor?.chain().focus().redo().run()} disabled={!editor?.can().redo()} />
                    <div style={{ width: 1, height: 20, backgroundColor: C.borderColor, margin: '0 4px' }} />
                    {/* Format presets dropdown */}
                    <div style={{ position: 'relative' }}>
                      <button
                        onClick={() => setPresetOpen((p) => !p)}
                        title="Format presets"
                        style={{
                          padding: '4px 8px', borderRadius: 3,
                          border: presetOpen ? `1px solid ${C.navy}` : `1px solid transparent`,
                          backgroundColor: presetOpen ? `rgba(26,58,92,0.1)` : 'transparent',
                          color: C.inkLight, cursor: 'pointer',
                          display: 'flex', alignItems: 'center', gap: 4,
                          fontFamily: "'Patrick Hand', cursive", fontSize: 12,
                        }}
                      >
                        <span className="material-symbols-outlined" style={{ fontSize: 16 }}>description</span>
                        Templates
                        <span className="material-symbols-outlined" style={{ fontSize: 14 }}>{presetOpen ? 'expand_less' : 'expand_more'}</span>
                      </button>
                      {presetOpen && (
                        <div style={{
                          position: 'absolute', top: '110%', left: 0, zIndex: 100,
                          ...graphCardStyle, minWidth: 160, boxShadow: '2px 4px 12px rgba(0,0,0,0.15)',
                          overflow: 'hidden',
                        }}>
                          {FORMAT_PRESETS.map((p) => (
                            <button
                              key={p.label}
                              onClick={() => applyPreset(p)}
                              style={{
                                display: 'flex', alignItems: 'center', gap: 8,
                                width: '100%', padding: '9px 14px',
                                background: 'none', border: 'none', cursor: 'pointer',
                                fontFamily: "'Patrick Hand', cursive", fontSize: 13, color: C.ink,
                                textAlign: 'left',
                              }}
                              onMouseEnter={(e) => (e.currentTarget.style.backgroundColor = 'rgba(26,58,92,0.07)')}
                              onMouseLeave={(e) => (e.currentTarget.style.backgroundColor = 'transparent')}
                            >
                              <span className="material-symbols-outlined" style={{ fontSize: 16, color: C.navy }}>{p.icon}</span>
                              {p.label}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                    {/* Grammar toggle */}
                    <button
                      onClick={() => setGrammarEnabled((g) => !g)}
                      title={grammarEnabled ? 'Disable grammar check' : 'Enable grammar check (Sapling AI)'}
                      style={{
                        padding: '4px 8px', borderRadius: 3,
                        border: grammarEnabled ? `1px solid #27ae60` : `1px solid transparent`,
                        backgroundColor: grammarEnabled ? `rgba(39,174,96,0.12)` : 'transparent',
                        color: grammarEnabled ? '#27ae60' : C.inkLight,
                        cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 4,
                        fontFamily: "'Patrick Hand', cursive", fontSize: 12,
                      }}
                    >
                      <span className="material-symbols-outlined" style={{ fontSize: 16 }}>spellcheck</span>
                      Grammar
                    </button>
                  </>
                )}
                {isReadOnly && (
                  <span style={{ fontFamily: "'Patrick Hand', cursive", fontSize: 12, color: C.marker, opacity: 0.8, padding: '0 4px' }}>
                    View only
                  </span>
                )}

                <div style={{ flex: 1 }} />

                {/* Collaborator avatars */}
                {activeDoc.collaborators.length > 0 && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: -4, marginRight: 8 }}>
                    {activeDoc.collaborators.slice(0, 4).map((c, i) => (
                      <div
                        key={c.collaboratorId}
                        title={`${c.email} (${c.permission})`}
                        style={{
                          width: 24, height: 24, borderRadius: '50%',
                          backgroundColor: CURSOR_COLORS[i % CURSOR_COLORS.length],
                          border: `2px solid ${C.cream}`,
                          marginLeft: i > 0 ? -8 : 0,
                          display: 'flex', alignItems: 'center', justifyContent: 'center',
                          fontFamily: "'Kalam', cursive", fontWeight: 700, fontSize: 10, color: '#fff',
                          zIndex: 10 - i,
                        }}
                      >
                        {c.email[0].toUpperCase()}
                      </div>
                    ))}
                  </div>
                )}

                {/* Save status */}
                <span className="retro-label" style={{
                  fontSize: 11, marginRight: 8,
                  color: saveStatus === 'saving' ? C.navy : saveStatus === 'unsaved' ? C.marker : C.inkLight,
                  opacity: 0.7,
                }}>
                  {saveStatus === 'saving' ? 'Saving…' : saveStatus === 'unsaved' ? 'Unsaved' : 'Saved'}
                </span>

                {/* Share button (owner only) */}
                {activeDoc.myPermission === 'owner' && (
                  <button
                    onClick={() => setShareOpen(true)}
                    className="sticky-wiggle"
                    style={{
                      padding: '5px 10px', marginRight: 6,
                      backgroundColor: C.stickyBlue, color: C.ink,
                      border: 'none', borderRadius: 3, boxShadow: '1px 2px 0 rgba(0,0,0,0.1)',
                      fontFamily: "'Patrick Hand', cursive", fontSize: 12, fontWeight: 700,
                      cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 5,
                    }}
                  >
                    <span className="material-symbols-outlined" style={{ fontSize: 14 }}>share</span>
                    Share
                  </button>
                )}

                {/* AI Coach toggle */}
                <button
                  onClick={() => setCoachOpen((p) => !p)}
                  className="sticky-wiggle"
                  style={{
                    padding: '5px 12px',
                    backgroundColor: coachOpen ? C.navy : '#bae6fd',
                    color: coachOpen ? '#fff' : C.ink,
                    border: 'none', borderRadius: 3, boxShadow: '1px 2px 0 rgba(0,0,0,0.12)',
                    fontFamily: "'Patrick Hand', cursive", fontSize: 12, fontWeight: 700,
                    cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 5,
                  }}
                >
                  <span className="material-symbols-outlined" style={{ fontSize: 15 }}>psychology</span>
                  AI Coach
                </button>
              </div>

              {/* Title */}
              <div style={{ padding: '16px 24px 0', backgroundColor: C.cream }}>
                <input
                  value={titleInput}
                  onChange={(e) => setTitleInput(e.target.value)}
                  onBlur={handleTitleBlur}
                  onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
                  placeholder="Untitled"
                  readOnly={isReadOnly}
                  style={{
                    width: '100%', border: 'none', outline: 'none',
                    backgroundColor: 'transparent',
                    fontFamily: "'Kalam', cursive", fontWeight: 700, fontSize: 26,
                    color: C.ink, padding: 0, marginBottom: 4,
                  }}
                />
                <p className="retro-label" style={{ fontSize: 11, opacity: 0.5 }}>
                  {activeDoc.wordCount} words
                </p>
              </div>

              {/* Editor body */}
              <div style={{ ...notebookBgStyle, flex: 1, overflowY: 'auto', padding: '16px 24px 48px' }}>
                {loadingDoc ? (
                  <div className="skeleton" style={{ height: 200, borderRadius: 3 }} />
                ) : (
                  <EditorContent
                    editor={editor}
                    style={{ fontFamily: "'Patrick Hand', cursive", fontSize: 15, color: C.ink, lineHeight: '32px', minHeight: 300, outline: 'none' }}
                  />
                )}
              </div>
            </>
          ) : (
            <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: 40, ...notebookBgStyle }}>
              <div style={{ ...graphCardStyle, padding: '32px 40px', textAlign: 'center', maxWidth: 400, boxShadow: '3px 4px 12px rgba(0,0,0,0.1)' }}>
                <span className="material-symbols-outlined" style={{ fontSize: 40, color: C.inkLight, opacity: 0.4, display: 'block', marginBottom: 12 }}>edit_note</span>
                <p className="retro-heading" style={{ fontSize: 20, marginBottom: 8 }}>Start writing</p>
                <p className="retro-label" style={{ fontSize: 13, marginBottom: 20, lineHeight: 1.5 }}>
                  Create a new document or select one from the list. Share with teammates to collaborate in real time.
                </p>
                <button
                  onClick={handleNewDoc}
                  className="sticky-wiggle"
                  style={{
                    padding: '10px 24px', backgroundColor: C.stickyYellow, color: C.ink,
                    border: 'none', borderRadius: 3, boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
                    fontFamily: "'Patrick Hand', cursive", fontSize: 14, fontWeight: 700, cursor: 'pointer',
                  }}
                >
                  + New Document
                </button>
              </div>
            </div>
          )}
        </div>

        {/* ── AI Coach sidebar ───────────────────────────────────────────── */}
        {coachOpen && activeDoc && (
          <div style={{
            width: 300, flexShrink: 0, borderLeft: `1px solid ${C.borderColor}`,
            display: 'flex', flexDirection: 'column', overflow: 'hidden', backgroundColor: C.cream,
          }}>
            <div style={{ padding: '12px 14px', borderBottom: `1px solid ${C.borderColor}`, backgroundColor: C.chalkBg }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span className="material-symbols-outlined" style={{ color: '#a7d9a2', fontSize: 18 }}>psychology</span>
                  <span style={{ fontFamily: "'Kalam', cursive", fontWeight: 700, fontSize: 14, color: '#f0f0e0' }}>Writing Coach</span>
                </div>
                <button onClick={() => setCoachOpen(false)} style={{ background: 'none', border: 'none', color: '#a0a08a', cursor: 'pointer', padding: 2 }}>
                  <span className="material-symbols-outlined" style={{ fontSize: 16 }}>close</span>
                </button>
              </div>
              <p style={{ fontFamily: "'Patrick Hand', cursive", fontSize: 11, color: '#a7d9a2', marginTop: 4, opacity: 0.8 }}>
                I'll help you think — not write for you.
              </p>
            </div>

            <div style={{ flex: 1, overflowY: 'auto', padding: '12px 12px 0' }}>
              {coachHistory.length === 0 && (
                <div style={{ textAlign: 'center', padding: '24px 12px' }}>
                  <span className="material-symbols-outlined" style={{ fontSize: 32, color: C.inkLight, opacity: 0.3, display: 'block', marginBottom: 8 }}>chat_bubble_outline</span>
                  <p className="retro-label" style={{ fontSize: 12, opacity: 0.6 }}>Ask me to help brainstorm, suggest structure, or explain a format style.</p>
                  <div style={{ marginTop: 14, display: 'flex', flexDirection: 'column', gap: 6 }}>
                    {['How should I structure a lab report?', 'Help me brainstorm ideas for my topic', 'What citation style for APA?'].map((s) => (
                      <button key={s} onClick={() => setCoachInput(s)} style={{
                        padding: '7px 10px', backgroundColor: C.stickyBlue, color: C.ink,
                        border: 'none', borderRadius: 3, fontFamily: "'Patrick Hand', cursive",
                        fontSize: 11, cursor: 'pointer', textAlign: 'left', boxShadow: '1px 2px 0 rgba(0,0,0,0.08)',
                      }}>{s}</button>
                    ))}
                  </div>
                </div>
              )}
              {coachHistory.map((msg, i) => (
                <div key={i} style={{ marginBottom: 10, display: 'flex', justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start' }}>
                  <div
                    className={msg.role === 'user' ? 'sticky-wiggle' : ''}
                    style={msg.role === 'user'
                      ? { backgroundColor: '#fef08a', borderRadius: 2, padding: '8px 12px', maxWidth: '85%', boxShadow: '1px 2px 5px rgba(0,0,0,0.12)', transform: 'rotate(-0.5deg)', fontFamily: "'Patrick Hand', cursive", fontSize: 13, color: C.ink, lineHeight: 1.5 }
                      : { ...graphCardStyle, padding: '10px 12px', maxWidth: '90%', fontFamily: "'Patrick Hand', cursive", fontSize: 13, color: C.ink, lineHeight: 1.6 }}
                  >
                    {msg.role === 'assistant'
                      ? <CoachMessageContent text={msg.content} />
                      : msg.content}
                  </div>
                </div>
              ))}
              {coachLoading && <TypingIndicator />}
              <div ref={coachEndRef} />
            </div>

            <div style={{ padding: '10px 12px', borderTop: `1px solid ${C.borderColor}`, backgroundColor: C.cream }}>
              <div style={{ display: 'flex', gap: 6 }}>
                <textarea
                  value={coachInput}
                  onChange={(e) => setCoachInput(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendCoachMessage(); } }}
                  placeholder="Ask the coach…"
                  rows={2}
                  style={{
                    flex: 1, padding: '8px 10px', fontFamily: "'Patrick Hand', cursive",
                    fontSize: 13, color: C.ink, backgroundColor: C.graphBg,
                    border: `1px solid ${C.borderColor}`, borderRadius: 3, outline: 'none', resize: 'none', lineHeight: 1.5,
                  }}
                />
                <button
                  onClick={sendCoachMessage}
                  disabled={!coachInput.trim() || coachLoading}
                  style={{
                    padding: '0 12px',
                    backgroundColor: coachInput.trim() && !coachLoading ? C.navy : C.borderColor,
                    color: coachInput.trim() && !coachLoading ? '#fff' : C.inkLight,
                    border: 'none', borderRadius: 3,
                    cursor: coachInput.trim() && !coachLoading ? 'pointer' : 'not-allowed',
                    display: 'flex', alignItems: 'center', transition: 'background-color 150ms ease',
                  }}
                >
                  <span className="material-symbols-outlined" style={{ fontSize: 18 }}>send</span>
                </button>
              </div>
              <p className="retro-label" style={{ fontSize: 10, opacity: 0.4, marginTop: 4 }}>Enter to send · Shift+Enter for newline</p>
            </div>
          </div>
        )}
      </div>

      {/* Tiptap + Yjs cursor styles */}
      <style>{`
        .ProseMirror { outline: none; min-height: 300px; }
        .ProseMirror h1 { font-family: 'Kalam', cursive; font-size: 2em; font-weight: 700; color: ${C.ink}; margin: 0.6em 0 0.3em; line-height: 1.2; }
        .ProseMirror h2 { font-family: 'Kalam', cursive; font-size: 1.5em; font-weight: 700; color: ${C.navy}; margin: 0.6em 0 0.3em; }
        .ProseMirror h3 { font-family: 'Kalam', cursive; font-size: 1.2em; font-weight: 700; color: ${C.inkLight}; margin: 0.6em 0 0.2em; }
        .ProseMirror p { margin: 0 0 0.5em; }
        .ProseMirror ul, .ProseMirror ol { padding-left: 1.5em; margin: 0.3em 0 0.5em; }
        .ProseMirror li { margin-bottom: 0.2em; }
        .ProseMirror blockquote { border-left: 3px solid ${C.navy}; padding-left: 12px; color: ${C.inkLight}; margin: 0.5em 0; font-style: italic; }
        .ProseMirror code { font-family: ui-monospace, monospace; background: rgba(99,102,241,0.08); padding: 1px 4px; border-radius: 3px; font-size: 0.9em; }
        .ProseMirror pre { background: #1e1e2e; color: #cdd6f4; border-radius: 4px; padding: 12px 16px; font-family: ui-monospace, monospace; font-size: 0.85em; overflow-x: auto; margin: 0.5em 0; }
        .ProseMirror pre code { background: none; padding: 0; color: inherit; }
        .ProseMirror hr { border: none; border-top: 2px solid ${C.borderColor}; margin: 1em 0; }
        /* Yjs collaboration cursors */
        .collaboration-cursor__caret { position: relative; margin-left: -1px; margin-right: -1px; border-left: 2px solid; border-right: 2px solid; word-break: normal; pointer-events: none; }
        .collaboration-cursor__label { position: absolute; top: -1.4em; left: -2px; font-size: 10px; font-family: 'Patrick Hand', cursive; font-weight: 700; white-space: nowrap; color: #fff; padding: 1px 4px; border-radius: 3px; user-select: none; pointer-events: none; }
        /* KaTeX math rendering */
        .ProseMirror .katex-display { margin: 0.5em 0; overflow-x: auto; }
        .ProseMirror .math-node { cursor: pointer; }
        .ProseMirror .math-node.ProseMirror-selectednode { outline: 2px solid ${C.navy}; border-radius: 2px; }
        /* Sapling grammar squiggles are injected by Sapling CSS — no override needed */
      `}</style>
    </Layout>
  );
};
