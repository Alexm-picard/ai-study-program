import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import type { Document, Flashcard, UserPreferences, ChatSession } from '../types/index';

// Circular progress SVG — r=88 → circumference ≈ 552.92
function CircularProgress({ percent }: { percent: number }) {
  const r = 88;
  const circumference = 2 * Math.PI * r;
  const offset = circumference * (1 - percent / 100);

  return (
    <div className="relative flex items-center justify-center">
      <div
        className="rounded-full flex items-center justify-center relative"
        style={{
          width: 192,
          height: 192,
          border: '12px solid var(--color-surface-container-highest)',
        }}
      >
        <svg
          className="absolute inset-0 w-full h-full -rotate-90"
          viewBox="0 0 192 192"
        >
          <circle
            cx="96"
            cy="96"
            r={r}
            fill="transparent"
            stroke="var(--color-primary)"
            strokeWidth="12"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            strokeLinecap="round"
          />
        </svg>
        <div className="text-center z-10">
          <span className="block font-newsreader text-4xl font-bold text-primary">
            {percent}%
          </span>
          <span className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant font-inter">
            Overall Today
          </span>
        </div>
      </div>
    </div>
  );
}

function ProgressBar({
  label,
  value,
  max,
  displayValue,
  color = 'bg-primary',
}: {
  label: string;
  value: number;
  max: number;
  displayValue: string;
  color?: string;
}) {
  const pct = Math.min(100, (value / max) * 100);
  return (
    <div className="space-y-2">
      <div className="flex justify-between text-xs font-bold uppercase tracking-wider text-on-surface-variant font-inter">
        <span>{label}</span>
        <span>{displayValue}</span>
      </div>
      <div className="h-2 w-full bg-surface-container-highest rounded-full overflow-hidden">
        <div className={`h-full ${color} rounded-full`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function getDocIcon(fileType: string) {
  switch (fileType.toUpperCase()) {
    case 'PDF': return { icon: 'picture_as_pdf', bg: 'bg-red-50', text: 'text-red-600' };
    case 'DOCX': return { icon: 'description', bg: 'bg-blue-50', text: 'text-blue-600' };
    case 'IMAGE': return { icon: 'image', bg: 'bg-green-50', text: 'text-green-600' };
    case 'AUDIO': return { icon: 'audio_file', bg: 'bg-purple-50', text: 'text-purple-600' };
    default: return { icon: 'description', bg: 'bg-slate-50', text: 'text-slate-600' };
  }
}

function getStatusBadge(status: string) {
  switch (status.toUpperCase()) {
    case 'COMPLETED': return { label: 'Vectorized', className: 'bg-green-100 text-green-700' };
    case 'PROCESSING': return { label: 'Processing', className: 'bg-yellow-100 text-yellow-700' };
    case 'PENDING': return { label: 'Pending', className: 'bg-blue-100 text-blue-700' };
    case 'FAILED': return { label: 'Failed', className: 'bg-red-100 text-red-700' };
    default: return { label: status, className: 'bg-slate-100 text-slate-600' };
  }
}

function timeAgo(dateStr: string): string {
  const parsed = new Date(dateStr.endsWith('Z') ? dateStr : dateStr + 'Z');
  const diff = Math.max(0, Date.now() - parsed.getTime());
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} minute${minutes !== 1 ? 's' : ''} ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hour${hours !== 1 ? 's' : ''} ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return 'Yesterday';
  return `${days} days ago`;
}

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
          api.getDocuments(1, 3),
          api.getDueFlashcards(100),
          api.getPreferences(),
          api.listChatSessions(),
        ]);
        if (cancelled) return;
        if (docsResult.status === 'fulfilled') setRecentDocs(docsResult.value.documents);
        if (cardsResult.status === 'fulfilled') setDueCards(cardsResult.value);
        if (prefsResult.status === 'fulfilled') setPrefs(prefsResult.value);
        if (sessionsResult.status === 'fulfilled') setSessions(sessionsResult.value.slice(0, 3));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    load();
    return () => { cancelled = true; };
  }, []);

  const dueCount = dueCards.length;
  const completedDocs = recentDocs.filter(d => d.processingStatus === 'COMPLETED').length;
  const totalDocs = recentDocs.length;
  const overallPct = totalDocs > 0 ? Math.round((completedDocs / totalDocs) * 100) : 0;
  const flashcardsGoal = prefs?.dailyFlashcardsGoal ?? 20;

  return (
    <Layout>
      <div className="max-w-7xl mx-auto">

        {/* Page Header */}
        <header className="mb-10">
          <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">
            Welcome back, {firstName}
          </p>
          <h2 className="font-newsreader text-4xl font-bold text-on-surface">
            Digital Workspace
          </h2>
        </header>

        {/* Bento Grid */}
        <div className="grid grid-cols-12 gap-6">

          {/* ── Daily Progress ── col-span-8 */}
          <section className="col-span-12 lg:col-span-8 bg-surface-container-low p-8 rounded-xl grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between mb-2">
                  <h3 className="font-newsreader text-2xl font-semibold">Daily Progress</h3>
                  <Link
                    to="/settings"
                    className="text-xs font-bold uppercase tracking-widest text-primary/60 hover:text-primary transition-colors font-inter"
                  >
                    Edit Goals
                  </Link>
                </div>
                <p className="text-sm text-on-surface-variant font-inter mb-6">
                  {totalDocs === 0
                    ? 'Upload your first document to get started.'
                    : `${completedDocs} of ${totalDocs} document${totalDocs !== 1 ? 's' : ''} fully vectorized.`}
                </p>
              </div>
              <div className="space-y-6">
                <ProgressBar
                  label="Documents Processed"
                  value={completedDocs}
                  max={Math.max(totalDocs, 1)}
                  displayValue={loading ? '—' : `${completedDocs} / ${totalDocs}`}
                />
                <ProgressBar
                  label="Flashcards Due"
                  value={Math.min(dueCount, flashcardsGoal)}
                  max={flashcardsGoal}
                  displayValue={loading ? '—' : `${dueCount} / ${flashcardsGoal} goal`}
                  color="bg-tertiary"
                />
              </div>
            </div>
            <div className="flex items-center justify-center">
              <CircularProgress percent={overallPct} />
            </div>
          </section>

          {/* ── Upcoming Reviews ── col-span-4 */}
          <section className="col-span-12 lg:col-span-4 bg-primary text-on-primary p-8 rounded-xl flex flex-col justify-between relative overflow-hidden group">
            <div className="absolute -top-12 -right-12 w-48 h-48 bg-white/5 rounded-full blur-3xl group-hover:bg-white/10 transition-all duration-700 pointer-events-none" />
            <div>
              <span className="material-symbols-outlined text-4xl mb-4 block">auto_awesome</span>
              <h3 className="font-newsreader text-3xl font-bold mb-2">Upcoming Reviews</h3>
              <p className="text-primary-fixed/70 text-sm leading-relaxed mb-6 font-inter">
                You have{' '}
                <span className="text-on-primary font-bold">
                  {loading ? '…' : `${dueCount} flashcard${dueCount !== 1 ? 's' : ''}`}
                </span>{' '}
                due for spaced repetition review today.
              </p>
            </div>
            <Link
              to="/flashcards"
              className="w-full bg-on-primary text-primary font-bold py-4 rounded-xl hover:bg-primary-fixed transition-all flex items-center justify-center space-x-2 text-sm"
            >
              <span>Start Study Session</span>
              <span className="material-symbols-outlined text-lg">arrow_forward</span>
            </Link>
          </section>

          {/* ── Recent Study Sessions ── col-span-5 */}
          <section className="col-span-12 lg:col-span-5 bg-surface-container-low p-8 rounded-xl flex flex-col">
            <div className="flex items-center justify-between mb-6">
              <div className="flex items-center space-x-3">
                <div className="bg-tertiary p-2 rounded-lg text-on-tertiary">
                  <span className="material-symbols-outlined text-xl">history_edu</span>
                </div>
                <h3 className="font-newsreader text-xl font-bold">Recent Sessions</h3>
              </div>
              <Link
                to="/history"
                className="text-xs font-bold uppercase tracking-widest text-primary/60 hover:text-primary transition-colors font-inter"
              >
                View All
              </Link>
            </div>

            {loading ? (
              <div className="space-y-3 flex-1">
                {[1, 2, 3].map(i => (
                  <div key={i} className="h-16 bg-surface-container-highest rounded-xl animate-pulse" />
                ))}
              </div>
            ) : sessions.length === 0 ? (
              <div className="flex-1 flex flex-col items-center justify-center py-6 text-center">
                <span className="material-symbols-outlined text-4xl text-slate-200 block mb-2">chat_bubble_outline</span>
                <p className="text-sm font-semibold text-slate-500">No sessions yet</p>
                <p className="text-xs text-slate-400 mt-1 font-inter">Start a study session to see your history here.</p>
                <Link
                  to="/study"
                  className="mt-4 bg-primary text-on-primary px-5 py-2 rounded-xl text-sm font-bold hover:opacity-90 transition-all"
                >
                  Start Studying
                </Link>
              </div>
            ) : (
              <div className="space-y-2 flex-1">
                {sessions.map(session => {
                  const modeColors: Record<string, string> = {
                    socratic: 'bg-purple-100 text-purple-700',
                    direct: 'bg-blue-100 text-blue-700',
                    recall: 'bg-green-100 text-green-700',
                    generate: 'bg-amber-100 text-amber-700',
                  };
                  const modeClass = modeColors[session.tutoringMode?.toLowerCase()] ?? 'bg-slate-100 text-slate-600';
                  const dateStr = session.lastMessageAt || session.createdAt;
                  return (
                    <Link
                      key={session.sessionId}
                      to={`/study?session=${session.sessionId}`}
                      className="flex items-center gap-4 p-4 rounded-xl hover:bg-surface-container-highest transition-all group"
                    >
                      <div className="w-9 h-9 rounded-full bg-surface-container-highest group-hover:bg-surface-container flex items-center justify-center flex-shrink-0">
                        <span className="material-symbols-outlined text-primary text-[18px]">psychology</span>
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-semibold text-on-surface truncate">{session.title || 'Untitled Session'}</p>
                        <p className="text-xs text-slate-400 font-inter mt-0.5">{timeAgo(dateStr)}</p>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        <span className={`text-[10px] font-bold uppercase tracking-tight px-2 py-0.5 rounded-full font-inter ${modeClass}`}>
                          {session.tutoringMode || 'Chat'}
                        </span>
                        <span className="material-symbols-outlined text-[16px] text-slate-300 group-hover:text-primary transition-colors">arrow_forward</span>
                      </div>
                    </Link>
                  );
                })}
              </div>
            )}

            {sessions.length > 0 && (
              <div className="mt-4 pt-4 border-t border-surface-container-high">
                <Link
                  to="/study"
                  className="flex items-center justify-center gap-2 text-sm font-bold text-primary/60 hover:text-primary transition-colors font-inter py-1"
                >
                  <span className="material-symbols-outlined text-[18px]">add</span>
                  New Session
                </Link>
              </div>
            )}
          </section>

          {/* ── Recently Accessed ── col-span-7 */}
          <section className="col-span-12 lg:col-span-7 bg-surface-container-lowest p-8 rounded-xl shadow-sm shadow-black/5">
            <div className="flex justify-between items-center mb-8">
              <h3 className="font-newsreader text-xl font-bold">Recently Accessed</h3>
              <Link
                to="/documents"
                className="text-xs font-bold uppercase tracking-widest text-primary/60 hover:text-primary transition-colors font-inter"
              >
                View Library
              </Link>
            </div>

            <div className="space-y-1">
              {loading ? (
                <p className="text-sm text-on-surface-variant font-inter py-4 text-center">Loading…</p>
              ) : recentDocs.length === 0 ? (
                <p className="text-sm text-on-surface-variant font-inter py-4 text-center">
                  No documents yet.
                </p>
              ) : (
                recentDocs.map((doc) => {
                  const { icon, bg, text } = getDocIcon(doc.fileType);
                  const { label, className } = getStatusBadge(doc.processingStatus);
                  return (
                    <div
                      key={doc.documentId}
                      className="flex items-center justify-between p-4 hover:bg-surface-container-low rounded-lg transition-all group cursor-pointer"
                    >
                      <div className="flex items-center space-x-4">
                        <div className={`w-10 h-12 rounded flex items-center justify-center flex-shrink-0 ${bg} ${text}`}>
                          <span className="material-symbols-outlined text-[20px]">{icon}</span>
                        </div>
                        <div>
                          <h4 className="text-sm font-semibold text-on-surface truncate max-w-[200px]" title={doc.title}>{doc.title}</h4>
                          <p className="text-xs text-on-surface-variant font-inter">
                            {timeAgo(doc.createdAt)}
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center space-x-4">
                        <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-tighter font-inter ${className}`}>
                          {label}
                        </span>
                        <button className="opacity-0 group-hover:opacity-100 p-2 text-slate-400 hover:text-primary transition-all">
                          <span className="material-symbols-outlined text-xl">more_vert</span>
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            <div className="mt-6 pt-4 border-t border-surface-container-high">
              <Link
                to="/documents"
                className="flex items-center justify-center space-x-2 text-sm font-bold text-primary/60 hover:text-primary transition-colors font-inter py-2"
              >
                <span>{recentDocs.length === 0 ? 'Upload your first document' : 'Go to Library'}</span>
                <span className="material-symbols-outlined text-lg">
                  {recentDocs.length === 0 ? 'upload_file' : 'folder_open'}
                </span>
              </Link>
            </div>
          </section>

        </div>
      </div>
    </Layout>
  );
};
