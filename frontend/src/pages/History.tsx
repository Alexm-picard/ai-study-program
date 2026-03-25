import { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Layout } from '../components/Layout';
import { api } from '../lib/api';
import type { ChatSession } from '../types/index';

const MODE_LABELS: Record<string, string> = {
  socratic_questioning: 'Socratic',
  direct_explanation: 'Direct',
  active_recall: 'Recall',
  flashcard_generation: 'Generate',
};

const MODE_COLORS: Record<string, string> = {
  socratic_questioning: 'bg-purple-50 text-purple-700',
  direct_explanation: 'bg-blue-50 text-blue-700',
  active_recall: 'bg-green-50 text-green-700',
  flashcard_generation: 'bg-amber-50 text-amber-700',
};

function parseUTC(dateStr: string): Date {
  return new Date(dateStr.endsWith('Z') ? dateStr : dateStr + 'Z');
}

function timeAgo(dateStr: string): string {
  const parsed = parseUTC(dateStr);
  const diff = Math.max(0, Date.now() - parsed.getTime());
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return 'Yesterday';
  if (days < 7) return `${days} days ago`;
  return parsed.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function groupSessions(sessions: ChatSession[]): { label: string; sessions: ChatSession[] }[] {
  const today = new Date().toDateString();
  const yesterday = new Date(Date.now() - 86400000).toDateString();
  const weekAgo = new Date(Date.now() - 7 * 86400000);

  const buckets: Record<string, ChatSession[]> = {};
  for (const s of sessions) {
    const d = parseUTC(s.createdAt);
    const label =
      d.toDateString() === today ? 'Today'
      : d.toDateString() === yesterday ? 'Yesterday'
      : d > weekAgo ? 'This Week'
      : d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
    if (!buckets[label]) buckets[label] = [];
    buckets[label].push(s);
  }

  const ORDER = ['Today', 'Yesterday', 'This Week'];
  return [
    ...ORDER.filter(l => buckets[l]).map(l => ({ label: l, sessions: buckets[l] })),
    ...Object.entries(buckets)
      .filter(([l]) => !ORDER.includes(l))
      .sort(([a], [b]) => b.localeCompare(a))
      .map(([label, sessions]) => ({ label, sessions })),
  ];
}

export const History = () => {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  useEffect(() => {
    api.listChatSessions()
      .then(setSessions)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const filtered = sessions.filter(s =>
    s.title.toLowerCase().includes(search.toLowerCase())
  );
  const groups = groupSessions(filtered);

  return (
    <Layout>
      <div className="max-w-3xl mx-auto">

        <header className="mb-10">
          <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Chat History</p>
          <h2 className="font-newsreader text-4xl font-bold text-on-surface">Study Sessions</h2>
        </header>

        {/* Search */}
        <div className="relative mb-8">
          <span className="absolute inset-y-0 left-0 flex items-center pl-3 text-slate-400">
            <span className="material-symbols-outlined text-[18px]">search</span>
          </span>
          <input
            id="history-search"
            name="history-search"
            type="search"
            placeholder="Search sessions…"
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="w-full pl-10 pr-4 py-3 bg-surface-container-low rounded-xl text-sm font-inter border-0 outline-none focus:ring-1 focus:ring-primary/20 placeholder:text-slate-400"
          />
        </div>

        {loading ? (
          <div className="space-y-3">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="h-16 bg-surface-container-low rounded-xl animate-pulse" />
            ))}
          </div>
        ) : groups.length === 0 ? (
          <div className="text-center py-20">
            <span className="material-symbols-outlined text-5xl text-slate-200 block mb-4">chat</span>
            <p className="font-semibold text-slate-500">
              {search ? 'No sessions match your search.' : 'No study sessions yet.'}
            </p>
            {!search && (
              <Link
                to="/study"
                className="mt-4 inline-flex items-center gap-2 bg-primary text-on-primary px-5 py-3 rounded-xl text-sm font-bold hover:opacity-90 transition-all"
              >
                <span className="material-symbols-outlined text-[18px]">add</span>
                Start Your First Session
              </Link>
            )}
          </div>
        ) : (
          <div className="space-y-8">
            {groups.map(({ label, sessions: group }) => (
              <div key={label}>
                <p className="text-xs font-bold uppercase tracking-widest text-slate-400 font-inter mb-3">
                  {label}
                </p>
                <div className="space-y-2">
                  {group.map(session => {
                    const modeKey = session.tutoringMode?.toLowerCase() ?? '';
                    const modeLabel = MODE_LABELS[modeKey] ?? 'Chat';
                    const modeColor = MODE_COLORS[modeKey] ?? 'bg-slate-100 text-slate-600';
                    return (
                      <button
                        key={session.sessionId}
                        onClick={() => navigate(`/study?session=${session.sessionId}`)}
                        className="w-full flex items-center gap-4 p-4 bg-surface-container-low hover:bg-surface-container rounded-xl transition-all text-left group"
                      >
                        <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center flex-shrink-0">
                          <span className="material-symbols-outlined text-primary text-[20px]">chat</span>
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="font-semibold text-sm text-on-surface truncate">{session.title}</p>
                          <p className="text-xs text-slate-400 font-inter mt-0.5">
                            {session.messageCount} message{session.messageCount !== 1 ? 's' : ''}{' '}
                            · {timeAgo(session.lastMessageAt || session.createdAt)}
                          </p>
                        </div>
                        <span className={`text-[10px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full flex-shrink-0 font-inter ${modeColor}`}>
                          {modeLabel}
                        </span>
                        <span className="material-symbols-outlined text-slate-300 group-hover:text-primary transition-colors text-[20px]">
                          chevron_right
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </Layout>
  );
};
