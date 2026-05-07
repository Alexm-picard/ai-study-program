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
  socratic_questioning: 'chip-info',
  direct_explanation: 'chip-muted',
  active_recall: 'chip-success',
  flashcard_generation: 'chip-warning',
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
      d.toDateString() === today
        ? 'Today'
        : d.toDateString() === yesterday
          ? 'Yesterday'
          : d > weekAgo
            ? 'This Week'
            : d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
    if (!buckets[label]) buckets[label] = [];
    buckets[label].push(s);
  }

  const ORDER = ['Today', 'Yesterday', 'This Week'];
  return [
    // buckets[l]! — the filter immediately before guarantees presence; the
    // non-null assertion is load-bearing because noUncheckedIndexedAccess
    // infers record lookup as possibly-undefined regardless of filter.
    ...ORDER.filter((l) => buckets[l]).map((l) => ({ label: l, sessions: buckets[l]! })),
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
    api
      .listChatSessions()
      .then(setSessions)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  const filtered = sessions.filter((s) => s.title.toLowerCase().includes(search.toLowerCase()));
  const groups = groupSessions(filtered);

  // Analytics
  const totalMessages = sessions.reduce((sum, s) => sum + s.messageCount, 0);

  return (
    <Layout>
      <div className="max-w-3xl mx-auto">
        {/* Header */}
        <div className="mb-8 flex items-center justify-between gap-4 flex-wrap">
          <div>
            <p className="page-eyebrow">Chat History</p>
            <h1 className="page-title">Study Sessions</h1>
          </div>
          <Link to="/study" className="btn btn-primary btn-md">
            <span className="material-symbols-outlined text-[17px]">add</span>
            New Session
          </Link>
        </div>

        {/* Quick stats */}
        {!loading && sessions.length > 0 && (
          <div className="grid grid-cols-3 gap-4 mb-8">
            {[
              { value: sessions.length, label: 'Sessions' },
              { value: totalMessages, label: 'Messages' },
              {
                value: sessions.length > 0 ? Math.round(totalMessages / sessions.length) : 0,
                label: 'Avg. msgs',
              },
            ].map(({ value, label }) => (
              <div
                key={label}
                className="p-4 text-center"
                style={{
                  backgroundColor: 'var(--retro-graph-bg)',
                  backgroundImage:
                    'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px), linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
                  backgroundSize: '24px 24px',
                  border: '1px solid #e0d9c8',
                  borderRadius: 3,
                  boxShadow: '2px 3px 8px rgba(0,0,0,0.07)',
                }}
              >
                <p className="text-2xl font-bold retro-heading">{value}</p>
                <p className="text-xs mt-0.5 font-medium uppercase tracking-wide retro-label">
                  {label}
                </p>
              </div>
            ))}
          </div>
        )}

        {/* Search */}
        <div className="relative mb-7">
          <span className="absolute inset-y-0 left-0 flex items-center pl-3.5 pointer-events-none">
            <span className="material-symbols-outlined text-[17px] text-on-surface-variant">
              search
            </span>
          </span>
          <input
            id="history-search"
            name="history-search"
            type="search"
            placeholder="Search sessions…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="input"
            style={{ paddingLeft: '2.5rem' }}
          />
        </div>

        {loading ? (
          <div className="space-y-3">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="h-16 skeleton rounded-xl" />
            ))}
          </div>
        ) : groups.length === 0 ? (
          <div className="text-center py-20">
            <div className="w-16 h-16 rounded-2xl bg-surface-container-high flex items-center justify-center mx-auto mb-4">
              <span className="material-symbols-outlined text-on-surface-variant text-2xl">
                chat_bubble_outline
              </span>
            </div>
            <p className="font-semibold text-on-surface-variant text-sm">
              {search ? 'No sessions match your search.' : 'No study sessions yet.'}
            </p>
            {!search && (
              <Link to="/study" className="btn btn-primary btn-md mt-5 inline-flex">
                <span className="material-symbols-outlined text-[17px]">add</span>
                Start Your First Session
              </Link>
            )}
          </div>
        ) : (
          <div className="space-y-8">
            {groups.map(({ label, sessions: group }) => (
              <div key={label}>
                <p
                  className="text-xs font-bold uppercase tracking-widest mb-3 retro-label"
                  style={{ opacity: 0.6 }}
                >
                  {label}
                </p>
                <div
                  className="overflow-hidden"
                  style={{
                    backgroundColor: 'var(--retro-graph-bg)',
                    backgroundImage:
                      'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px), linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
                    backgroundSize: '24px 24px',
                    border: '1px solid #e0d9c8',
                    borderRadius: 3,
                  }}
                >
                  <div className="divide-y" style={{ borderColor: '#e0d9c8' }}>
                    {group.map((session) => {
                      const modeKey = session.tutoringMode?.toLowerCase() ?? '';
                      const modeLabel = MODE_LABELS[modeKey] ?? 'Chat';
                      const modeColor = MODE_COLORS[modeKey] ?? 'chip-muted';
                      return (
                        <button
                          key={session.sessionId}
                          onClick={() => navigate(`/study?session=${session.sessionId}`)}
                          className="w-full flex items-center gap-4 px-5 py-4 hover:bg-black/5 transition-colors text-left group"
                        >
                          <div
                            className="w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0"
                            style={{ backgroundColor: 'rgba(26,58,92,0.1)' }}
                          >
                            <span
                              className="material-symbols-outlined text-[17px]"
                              style={{ color: 'var(--retro-navy)' }}
                            >
                              chat
                            </span>
                          </div>
                          <div className="flex-1 min-w-0">
                            <p className="font-semibold text-sm text-on-surface truncate">
                              {session.title || 'Untitled Session'}
                            </p>
                            <p className="text-xs text-on-surface-variant mt-0.5">
                              {session.messageCount} message{session.messageCount !== 1 ? 's' : ''}{' '}
                              &middot; {timeAgo(session.lastMessageAt || session.createdAt)}
                            </p>
                          </div>
                          <span
                            className={`text-[10px] font-bold uppercase tracking-wide px-2.5 py-1 rounded-full flex-shrink-0 ${modeColor}`}
                          >
                            {modeLabel}
                          </span>
                          <span className="material-symbols-outlined text-on-surface-variant/30 group-hover:text-primary transition-colors text-[18px]">
                            chevron_right
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </Layout>
  );
};
