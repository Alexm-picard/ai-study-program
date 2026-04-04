import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import type { Document, Flashcard, UserPreferences, ChatSession } from '../types/index';

// ── Helpers ───────────────────────────────────────────────────────────────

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

function getDocMeta(fileType: string): { icon: string; bg: string; text: string } {
  switch (fileType.toUpperCase()) {
    case 'PDF':   return { icon: 'picture_as_pdf', bg: 'bg-error-container',     text: 'text-error' };
    case 'DOCX':  return { icon: 'description',    bg: 'bg-primary-container',   text: 'text-on-primary-container' };
    case 'IMAGE': return { icon: 'image',           bg: 'bg-tertiary-container',  text: 'text-on-tertiary-container' };
    case 'AUDIO': return { icon: 'audio_file',      bg: 'bg-secondary-container', text: 'text-on-secondary-container' };
    default:      return { icon: 'article',         bg: 'bg-surface-container',   text: 'text-on-surface-variant' };
  }
}

function getStatusMeta(status: string): { label: string; chip: string } {
  switch (status.toUpperCase()) {
    case 'COMPLETED':  return { label: 'Ready',      chip: 'chip-success' };
    case 'PROCESSING': return { label: 'Processing', chip: 'chip-warning' };
    case 'PENDING':    return { label: 'Pending',    chip: 'chip-info' };
    case 'FAILED':     return { label: 'Failed',     chip: 'chip-error' };
    default:           return { label: status,       chip: 'chip-muted' };
  }
}

// ── Retro style objects ────────────────────────────────────────────────────

const graphCardStyle: React.CSSProperties = {
  backgroundColor: '#f8f7ee',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 3,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.08)',
};

// ── Stat card ─────────────────────────────────────────────────────────────

function StatCard({
  icon,
  label,
  value,
  sub,
  loading,
  to,
  iconBg,
  iconColor,
}: {
  icon: string;
  label: string;
  value: string | number;
  sub?: string;
  loading?: boolean;
  to?: string;
  iconBg?: string;
  iconColor?: string;
}) {
  const inner = (
    <div className="p-5 flex items-start gap-4 transition-all duration-150 hover:shadow-md" style={graphCardStyle}>
      <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${iconBg ?? 'bg-primary/10'}`}>
        <span className={`material-symbols-outlined text-[20px] ${iconColor ?? 'text-primary'}`}>{icon}</span>
      </div>
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide retro-label">{label}</p>
        {loading ? (
          <div className="skeleton h-6 w-16 mt-1 rounded" />
        ) : (
          <p className="text-xl font-bold mt-0.5 leading-none retro-heading">{value}</p>
        )}
        {sub && !loading && (
          <p className="text-xs mt-1 retro-label">{sub}</p>
        )}
      </div>
    </div>
  );
  if (to) return <Link to={to}>{inner}</Link>;
  return inner;
}

// ── Session row ───────────────────────────────────────────────────────────

const MODE_CHIP: Record<string, string> = {
  socratic_questioning: 'chip-info',
  direct_explanation:   'chip-muted',
  active_recall:        'chip-success',
  flashcard_generation: 'chip-warning',
};
const MODE_LABELS: Record<string, string> = {
  socratic_questioning: 'Socratic',
  direct_explanation:   'Direct',
  active_recall:        'Recall',
  flashcard_generation: 'Generate',
};

// ── Page ──────────────────────────────────────────────────────────────────

export const Home = () => {
  const { user } = useAuth();
  const firstName = user?.firstName ?? 'there';

  const [recentDocs, setRecentDocs] = useState<Document[]>([]);
  const [dueCards, setDueCards] = useState<Flashcard[]>([]);
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [docsResult, cardsResult, prefsResult, sessionsResult] = await Promise.allSettled([
          api.getDocuments(1, 4),
          api.getDueFlashcards(100),
          api.getPreferences(),
          api.listChatSessions(),
        ]);
        if (cancelled) return;
        if (docsResult.status === 'fulfilled') setRecentDocs(docsResult.value.documents);
        if (cardsResult.status === 'fulfilled') setDueCards(cardsResult.value);
        if (prefsResult.status === 'fulfilled') setPrefs(prefsResult.value);
        if (sessionsResult.status === 'fulfilled') setSessions(sessionsResult.value.slice(0, 4));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => { cancelled = true; };
  }, []);

  // Suppress unused prefs warning — used for future goal display
  void prefs;

  const dueCount = dueCards.length;
  const docCount = recentDocs.length;

  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const isNewUser = !loading && recentDocs.length === 0 && sessions.length === 0;

  return (
    <Layout>
      {/* ── Page header ─────────────────────────────────────────────── */}
      <div className="mb-8 flex items-start justify-between gap-4 flex-wrap">
        <div>
          <p className="page-eyebrow">{greeting}</p>
          <h1 className="page-title">{firstName}</h1>
          {!loading && (
            <p className="text-sm text-on-surface-variant mt-1.5">
              {isNewUser
                ? 'Upload your first document to get started.'
                : `${docCount} document${docCount !== 1 ? 's' : ''} in your library · ${dueCount} card${dueCount !== 1 ? 's' : ''} due`}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <Link
            to="/study"
            className="btn btn-secondary btn-md"
          >
            <span className="material-symbols-outlined text-[17px]">chat</span>
            Study
          </Link>
          <Link
            to="/documents"
            className="btn btn-primary btn-md"
          >
            <span className="material-symbols-outlined text-[17px]">upload_file</span>
            Upload
          </Link>
        </div>
      </div>

      {/* ── New user onboarding ──────────────────────────────────────── */}
      {isNewUser && (
        <section className="mb-8 p-7" style={{ ...graphCardStyle, borderRadius: 3 }}>
          <div className="flex items-start gap-5">
            <div className="w-12 h-12 rounded-2xl flex items-center justify-center flex-shrink-0" style={{ backgroundColor: 'rgba(26,58,92,0.12)' }}>
              <span
                className="material-symbols-outlined text-primary text-2xl"
                style={{ fontVariationSettings: "'FILL' 1" }}
              >
                rocket_launch
              </span>
            </div>
            <div className="flex-1">
              <h2 className="font-semibold text-on-surface text-base mb-1">Welcome to StudyForesight</h2>
              <p className="text-sm text-on-surface-variant leading-relaxed mb-5 max-w-prose">
                Upload a document to get started — StudyForesight will extract key concepts, generate flashcards with spaced repetition scheduling, and let you chat with your notes using AI.
              </p>
              <div className="flex items-center gap-3 flex-wrap">
                <Link to="/documents" className="btn btn-primary btn-md">
                  <span className="material-symbols-outlined text-[17px]">upload_file</span>
                  Upload your first document
                </Link>
                <Link to="/study" className="btn btn-secondary btn-md">
                  <span className="material-symbols-outlined text-[17px]">chat</span>
                  Try the AI study chat
                </Link>
              </div>
            </div>
          </div>
          {/* Step indicators */}
          <div className="mt-6 grid grid-cols-3 gap-3">
            {[
              { icon: 'upload_file', label: 'Upload a document', done: false },
              { icon: 'auto_awesome', label: 'AI generates flashcards', done: false },
              { icon: 'school', label: 'Review with spaced repetition', done: false },
            ].map(({ icon, label }, i) => (
              <div key={i} className="flex items-center gap-2.5 text-sm text-on-surface-variant">
                <div className="w-7 h-7 rounded-full bg-surface-container-high flex items-center justify-center text-xs font-bold text-on-surface-variant flex-shrink-0">
                  {i + 1}
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="material-symbols-outlined text-[14px]">{icon}</span>
                  <span className="leading-tight text-xs">{label}</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* ── Stats row ───────────────────────────────────────────────── */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <StatCard
          icon="folder_open"
          label="Documents"
          value={loading ? '' : docCount}
          sub="in your library"
          loading={loading}
          to="/documents"
          iconBg="bg-primary/10"
          iconColor="text-primary"
        />
        <StatCard
          icon="quiz"
          label="Cards due"
          value={loading ? '' : dueCount}
          sub={dueCount > 0 ? 'ready for review' : 'all caught up'}
          loading={loading}
          to="/flashcards"
          iconBg={dueCount > 0 ? 'bg-tertiary/10' : 'bg-tertiary/10'}
          iconColor="text-tertiary"
        />
        <StatCard
          icon="chat_bubble"
          label="Sessions"
          value={loading ? '' : sessions.length}
          sub="total conversations"
          loading={loading}
          to="/history"
          iconBg="bg-surface-container-high"
          iconColor="text-on-surface-variant"
        />
        <StatCard
          icon="local_fire_department"
          label="Streak"
          value={loading ? '' : `${sessions.length > 0 ? 1 : 0}d`}
          sub="study days"
          loading={loading}
          iconBg="bg-surface-container-high"
          iconColor="text-on-surface-variant"
        />
      </div>

      {/* ── Two-column content area ─────────────────────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">

        {/* ── Recent documents — col-span-3 ──────────────────────────── */}
        <section className="lg:col-span-3 overflow-hidden" style={{ ...graphCardStyle, borderRadius: 3 }}>
          <div className="flex items-center justify-between px-6 py-4" style={{ borderBottom: '1px solid #e0d9c8' }}>
            <h2 className="text-sm retro-heading">Recent Documents</h2>
            <Link
              to="/documents"
              className="text-xs font-semibold text-primary hover:opacity-80 transition-opacity flex items-center gap-1"
            >
              View all
              <span className="material-symbols-outlined text-[14px]">arrow_forward</span>
            </Link>
          </div>

          {loading ? (
            <div className="divide-y" style={{ borderColor: '#e0d9c8' }}>
              {[1, 2, 3].map(i => (
                <div key={i} className="flex items-center gap-4 px-6 py-4">
                  <div className="skeleton w-10 h-11 rounded-lg flex-shrink-0" />
                  <div className="flex-1 space-y-2">
                    <div className="skeleton h-4 w-48 rounded" />
                    <div className="skeleton h-3 w-24 rounded" />
                  </div>
                </div>
              ))}
            </div>
          ) : recentDocs.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-center px-6">
              <div className="w-14 h-14 rounded-2xl flex items-center justify-center mb-4" style={{ backgroundColor: '#e5e0cc' }}>
                <span className="material-symbols-outlined text-2xl" style={{ color: '#8a7f6e' }}>folder_open</span>
              </div>
              <p className="font-semibold text-on-surface-variant text-sm">No documents yet</p>
              <p className="text-xs text-on-surface-variant/60 mt-1 max-w-xs">Upload a PDF, DOCX, or text file to start generating flashcards.</p>
              <Link to="/documents" className="btn btn-primary btn-sm mt-5">
                <span className="material-symbols-outlined text-[15px]">upload_file</span>
                Upload document
              </Link>
            </div>
          ) : (
            <div className="divide-y" style={{ borderColor: '#e0d9c8' }}>
              {recentDocs.map(doc => {
                const { icon, bg, text } = getDocMeta(doc.fileType);
                const { label, chip } = getStatusMeta(doc.processingStatus);
                return (
                  <div
                    key={doc.documentId}
                    className="flex items-center gap-4 px-6 py-4 hover:bg-black/5 transition-colors group cursor-default"
                  >
                    <div className={`w-10 h-11 rounded-lg flex items-center justify-center flex-shrink-0 ${bg}`}>
                      <span className={`material-symbols-outlined text-[19px] ${text}`}>{icon}</span>
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-semibold text-on-surface truncate" title={doc.title}>
                        {doc.title}
                      </p>
                      <p className="text-xs text-on-surface-variant mt-0.5">{timeAgo(doc.createdAt)}</p>
                    </div>
                    <span className={`text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full flex-shrink-0 ${chip}`}>
                      {label}
                    </span>
                  </div>
                );
              })}
              <div className="px-6 py-3">
                <Link
                  to="/documents"
                  className="flex items-center justify-center gap-2 text-sm font-semibold text-on-surface-variant hover:text-primary transition-colors py-1"
                >
                  <span className="material-symbols-outlined text-[16px]">add</span>
                  Upload more documents
                </Link>
              </div>
            </div>
          )}
        </section>

        {/* ── Right column — col-span-2 ────────────────────────────── */}
        <div className="lg:col-span-2 space-y-4">

          {/* ── Flashcard CTA ──────────────────────────────────────── */}
          <section className="p-6 relative overflow-hidden" style={{ backgroundColor: '#1e3320', borderRadius: 3, boxShadow: '2px 3px 8px rgba(0,0,0,0.15)' }}>
            <div className="absolute -top-8 -right-8 w-32 h-32 rounded-full pointer-events-none" style={{ backgroundColor: 'rgba(255,255,255,0.04)' }} />
            <div className="absolute -bottom-10 -left-6 w-28 h-28 rounded-full pointer-events-none" style={{ backgroundColor: 'rgba(255,255,255,0.04)' }} />
            <div className="relative">
              <span
                className="material-symbols-outlined text-3xl mb-3 block"
                style={{ color: 'rgba(240,240,224,0.7)', fontVariationSettings: "'FILL' 1" }}
              >
                quiz
              </span>
              <h3 className="font-bold text-lg leading-tight mb-1 retro-heading" style={{ color: '#f0f0e0' }}>
                {loading ? '…' : dueCount > 0
                  ? `${dueCount} card${dueCount !== 1 ? 's' : ''} to review`
                  : 'All caught up'}
              </h3>
              <p className="text-sm leading-relaxed mb-4 retro-label" style={{ color: 'rgba(240,240,224,0.7)' }}>
                {dueCount > 0
                  ? 'Your spaced repetition queue is ready. Review now to lock in your learning.'
                  : 'No flashcards are due right now. Check back later or generate new cards.'}
              </p>
              <Link
                to="/flashcards"
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-semibold transition-colors"
                style={{ backgroundColor: 'rgba(255,255,255,0.15)', color: '#f0f0e0', fontFamily: "'Patrick Hand', cursive" }}
              >
                {dueCount > 0 ? 'Start review' : 'Browse flashcards'}
                <span className="material-symbols-outlined text-[16px]">arrow_forward</span>
              </Link>
            </div>
          </section>

          {/* ── Recent sessions ────────────────────────────────────── */}
          <section className="overflow-hidden" style={{ ...graphCardStyle, borderRadius: 3 }}>
            <div className="flex items-center justify-between px-5 py-4" style={{ borderBottom: '1px solid #e0d9c8' }}>
              <h2 className="text-sm retro-heading">Recent Sessions</h2>
              <Link
                to="/history"
                className="text-xs font-semibold text-primary hover:opacity-80 transition-opacity flex items-center gap-1"
              >
                View all
                <span className="material-symbols-outlined text-[14px]">arrow_forward</span>
              </Link>
            </div>

            {loading ? (
              <div className="p-3 space-y-2">
                {[1, 2].map(i => <div key={i} className="skeleton h-14 w-full rounded-xl" />)}
              </div>
            ) : sessions.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-10 text-center px-5">
                <span className="material-symbols-outlined text-2xl text-on-surface-variant/30 block mb-2">
                  chat_bubble_outline
                </span>
                <p className="text-xs text-on-surface-variant">No sessions yet</p>
                <Link to="/study" className="btn btn-primary btn-sm mt-3">
                  Start studying
                </Link>
              </div>
            ) : (
              <div className="p-2 space-y-0.5">
                {sessions.map(session => {
                  const modeKey = session.tutoringMode?.toLowerCase() ?? '';
                  const modeLabel = MODE_LABELS[modeKey] ?? 'Chat';
                  const modeChip = MODE_CHIP[modeKey] ?? 'chip-muted';
                  const dateStr = session.lastMessageAt || session.createdAt;
                  return (
                    <Link
                      key={session.sessionId}
                      to={`/study?session=${session.sessionId}`}
                      className="flex items-center gap-3 px-3 py-3 rounded-lg hover:bg-black/5 transition-colors group"
                    >
                      <div className="w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0" style={{ backgroundColor: 'rgba(26,58,92,0.1)' }}>
                        <span className="material-symbols-outlined text-[16px]" style={{ color: '#1a3a5c' }}>chat</span>
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-semibold text-on-surface truncate">
                          {session.title || 'Untitled Session'}
                        </p>
                        <p className="text-xs text-on-surface-variant">{timeAgo(dateStr)}</p>
                      </div>
                      <span className={`text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full flex-shrink-0 ${modeChip}`}>
                        {modeLabel}
                      </span>
                    </Link>
                  );
                })}
                <div className="pt-1 pb-1">
                  <Link
                    to="/study"
                    className="flex items-center justify-center gap-2 text-xs font-semibold text-on-surface-variant hover:text-primary transition-colors px-3 py-2"
                  >
                    <span className="material-symbols-outlined text-[14px]">add</span>
                    New session
                  </Link>
                </div>
              </div>
            )}
          </section>
        </div>
      </div>
    </Layout>
  );
};
