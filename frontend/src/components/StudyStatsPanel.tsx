import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import type { ChatSession } from '../types/index';

/**
 * Compute a study streak in days from the set of distinct ISO dates on
 * which the user had any study activity (chat message or flashcard
 * review). Mirrors the backend streak semantics.
 */
function computeStreak(sessions: ChatSession[]): number {
  if (!sessions.length) return 0;
  const dates = new Set(sessions.map((s) => (s.lastMessageAt || s.createdAt).split('T')[0]));
  // Check both today and yesterday as possible streak-starting anchors so a
  // user who hasn't logged in today yet but did yesterday still sees a streak.
  for (let startOffset = 0; startOffset <= 1; startOffset++) {
    const cur = new Date();
    cur.setDate(cur.getDate() - startOffset);
    let count = 0;
    for (let i = 0; i <= 365; i++) {
      if (dates.has(cur.toISOString().split('T')[0])) {
        count++;
        cur.setDate(cur.getDate() - 1);
      } else {
        break;
      }
    }
    if (count > 0) return count;
  }
  return 0;
}

/**
 * Small dropdown surfaced from the "bolt" icon in the Layout header.
 * Shows the current streak and two CTAs to keep momentum up.
 */
export function StudyStatsPanel({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    api
      .listChatSessions()
      .then((data) => {
        if (!cancelled) setSessions(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const streak = useMemo(() => computeStreak(sessions), [sessions]);

  return (
    <div
      className="absolute right-0 top-11 w-64 rounded-xl shadow-2xl z-50 overflow-hidden"
      style={{ backgroundColor: 'var(--retro-paper-dark)', border: '1px solid var(--retro-tan)' }}
      role="dialog"
      aria-label="Study streak"
    >
      <div className="p-4" style={{ borderBottom: '1px solid var(--retro-tan)' }}>
        <div className="flex items-center gap-3">
          <div
            className="w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0"
            style={{ backgroundColor: '#e5e0cc' }}
            aria-hidden="true"
          >
            <span className="material-symbols-outlined text-[20px] text-warning">
              local_fire_department
            </span>
          </div>
          <div>
            {loading ? (
              <div className="skeleton h-6 w-12 mb-1" />
            ) : (
              <p className="text-lg font-bold leading-none retro-heading">
                {streak}{' '}
                <span className="text-sm font-normal retro-label">
                  day{streak !== 1 ? 's' : ''}
                </span>
              </p>
            )}
            <p className="text-xs retro-label">Study streak</p>
          </div>
        </div>
      </div>
      <div className="p-3 space-y-2">
        <button
          onClick={() => {
            navigate('/study');
            onClose();
          }}
          className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-semibold hover:opacity-90 transition-opacity sticky-wiggle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          style={{
            backgroundColor: 'var(--retro-sticky-yellow)',
            color: 'var(--retro-ink)',
            fontFamily: "'Patrick Hand', cursive",
            boxShadow: '2px 2px 0 rgba(0,0,0,0.12)',
          }}
        >
          <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
            psychology
          </span>
          Start Study Session
        </button>
        <button
          onClick={() => {
            navigate('/flashcards');
            onClose();
          }}
          className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-semibold hover:bg-black/5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          style={{
            backgroundColor: 'var(--retro-paper-darker)',
            color: 'var(--retro-ink)',
            fontFamily: "'Patrick Hand', cursive",
          }}
        >
          <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
            quiz
          </span>
          Review Flashcards
        </button>
      </div>
    </div>
  );
}

export default StudyStatsPanel;
