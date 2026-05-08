import type { ChatSession } from '../../types';
import { MODE_ICONS, MODE_SHORT, TUTORING_MODE_LABELS, type TutoringMode } from './index';

/**
 * Left sidebar on the Study page: new-chat button, tutoring mode switcher,
 * and the list of prior sessions.
 *
 * Extracted from pages/Study.tsx — kept free of data-fetching so the parent
 * owns all API calls and error handling. This component is a pure render
 * of the passed props.
 */

export interface SessionListProps {
  sessions: ChatSession[];
  currentSessionId: string | null;
  tutoringMode: TutoringMode;
  onSelectSession: (sessionId: string) => void;
  onDeleteSession: (sessionId: string, event: React.MouseEvent) => void;
  onStartNewSession: () => void;
  onChangeMode: (mode: TutoringMode) => void;
  formatDate: (iso: string) => string;
}

export function SessionList({
  sessions,
  currentSessionId,
  tutoringMode,
  onSelectSession,
  onDeleteSession,
  onStartNewSession,
  onChangeMode,
  formatDate,
}: SessionListProps) {
  return (
    <div
      className="w-64 flex-shrink-0 flex-col hidden md:flex"
      style={{
        backgroundColor: 'var(--retro-paper-dark)',
        borderRight: '1px solid var(--retro-tan)',
      }}
      aria-label="Chat sessions"
    >
      <div className="p-4 space-y-3" style={{ borderBottom: '1px solid var(--retro-tan)' }}>
        <button
          onClick={onStartNewSession}
          className="w-full flex items-center justify-center gap-2 py-2.5 px-4 hover:opacity-90 text-sm font-semibold rounded-lg transition-all active:scale-[0.98] sticky-wiggle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          style={{
            backgroundColor: 'var(--retro-sticky-yellow)',
            color: 'var(--retro-on-sticky-yellow)',
            boxShadow: '2px 3px 0 rgba(0,0,0,0.15)',
            fontFamily: "'Patrick Hand', cursive",
          }}
        >
          <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
            add
          </span>
          New Chat
        </button>

        <div
          className="grid grid-cols-2 gap-1 p-1 rounded-lg"
          style={{ backgroundColor: 'var(--retro-paper-darker)' }}
          role="radiogroup"
          aria-label="Tutoring mode"
        >
          {(Object.entries(MODE_SHORT) as [TutoringMode, string][]).map(([val, label]) => {
            const active = tutoringMode === val;
            return (
              <button
                key={val}
                onClick={() => onChangeMode(val)}
                title={TUTORING_MODE_LABELS[val]}
                role="radio"
                aria-checked={active}
                className="flex items-center gap-1.5 text-xs font-semibold py-2 px-2.5 rounded-md transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  backgroundColor: active ? 'var(--retro-cream)' : 'transparent',
                  color: active ? 'var(--retro-navy)' : 'var(--retro-ink-light)',
                  boxShadow: active ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                }}
              >
                <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
                  {MODE_ICONS[val]}
                </span>
                {label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-0.5" role="list">
        {sessions.length === 0 && (
          <p className="text-xs text-on-surface-variant text-center mt-8">No conversations yet</p>
        )}
        {sessions.map((session) => {
          const active = currentSessionId === session.sessionId;
          return (
            <div
              key={session.sessionId}
              onClick={() => onSelectSession(session.sessionId)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectSession(session.sessionId);
                }
              }}
              tabIndex={0}
              role="listitem"
              aria-current={active ? 'true' : undefined}
              className="group flex items-start justify-between p-3 rounded-lg cursor-pointer transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              style={{
                backgroundColor: active ? 'rgba(26,58,92,0.1)' : 'transparent',
                color: active ? 'var(--retro-navy)' : 'var(--retro-ink)',
                fontFamily: "'Patrick Hand', cursive",
              }}
            >
              <div className="flex-1 min-w-0 mr-1">
                <p className="text-sm font-semibold truncate">{session.title || 'Untitled'}</p>
                <p className="text-xs text-on-surface-variant mt-0.5">
                  {session.lastMessageAt
                    ? formatDate(session.lastMessageAt)
                    : formatDate(session.createdAt)}
                </p>
              </div>
              <button
                onClick={(e) => onDeleteSession(session.sessionId, e)}
                className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100 text-on-surface-variant hover:text-error transition-all p-1 rounded-lg hover:bg-error/10 flex-shrink-0 mt-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-error"
                aria-label={`Delete conversation "${session.title || 'Untitled'}"`}
              >
                <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
                  close
                </span>
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default SessionList;
