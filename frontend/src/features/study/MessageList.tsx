import { type RefObject } from 'react';
import type { ChatMessage } from '../../types';
import { MessageBubble, TUTORING_MODE_LABELS, TypingIndicator, type TutoringMode } from './index';

/**
 * Scrolling transcript area on the Study page. Owns the five render
 * cases (empty-no-session, loading, empty-with-session, the "show
 * earlier" CTA, and the actual message bubbles) plus the typing
 * indicator and error banner.
 *
 * Pure presentational — parent owns all data-fetching and callbacks.
 */

export interface MessageListProps {
  currentSessionId: string | null;
  loadingSession: boolean;
  loading: boolean;
  messages: ChatMessage[];
  visibleMessages: ChatMessage[];
  hiddenEarlierCount: number;
  tutoringMode: TutoringMode;
  error: string;
  onStartNewSession: () => void;
  onShowEarlier: () => void;
  onFollowUp: (question: string) => void;
  onFlashcardSaved: (message: string) => void;
  messagesEndRef: RefObject<HTMLDivElement | null>;
}

export function MessageList({
  currentSessionId,
  loadingSession,
  loading,
  messages,
  visibleMessages,
  hiddenEarlierCount,
  tutoringMode,
  error,
  onStartNewSession,
  onShowEarlier,
  onFollowUp,
  onFlashcardSaved,
  messagesEndRef,
}: MessageListProps) {
  return (
    <div className="flex-1 min-h-0 overflow-y-auto px-5 lg:px-8 py-6" role="log" aria-live="polite">
      {!currentSessionId && !loadingSession && (
        <div className="h-full flex flex-col items-center justify-center text-center">
          <div
            className="w-16 h-16 rounded-2xl bg-primary/10 flex items-center justify-center mb-5"
            aria-hidden="true"
          >
            <span className="material-symbols-outlined text-primary text-3xl">chat</span>
          </div>
          <p className="text-lg font-bold text-on-surface mb-1">Start a conversation</p>
          <p className="text-sm text-on-surface-variant max-w-xs leading-relaxed">
            Ask anything about your study materials. StudyForesight uses your uploaded documents to
            answer.
          </p>
          <button onClick={onStartNewSession} className="btn btn-primary btn-md mt-6">
            <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
              add
            </span>
            New Chat
          </button>
        </div>
      )}

      {loadingSession && (
        <div className="h-full flex items-center justify-center">
          <div className="spinner" aria-label="Loading session" />
        </div>
      )}

      {!loadingSession && currentSessionId && messages.length === 0 && (
        <div className="h-full flex flex-col items-center justify-center text-center">
          <span
            className="material-symbols-outlined text-4xl text-on-surface-variant/20 block mb-3"
            aria-hidden="true"
          >
            chat_bubble_outline
          </span>
          <p className="text-sm font-semibold text-on-surface-variant">Session ready</p>
          <p className="text-xs text-on-surface-variant/60 mt-1">
            Mode: {TUTORING_MODE_LABELS[tutoringMode]}
          </p>
        </div>
      )}

      {!loadingSession && hiddenEarlierCount > 0 && (
        <button
          type="button"
          onClick={onShowEarlier}
          className="mx-auto my-3 px-3 py-1.5 text-xs rounded-full border border-outline-variant/40 bg-surface-container-low hover:bg-surface-container transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Show {hiddenEarlierCount} earlier message{hiddenEarlierCount === 1 ? '' : 's'}
        </button>
      )}

      {!loadingSession &&
        visibleMessages.map((msg) => (
          <MessageBubble
            key={msg.messageId}
            message={msg}
            onFollowUp={onFollowUp}
            onFlashcardSaved={onFlashcardSaved}
          />
        ))}

      {loading && (
        <div className="flex justify-start mb-5">
          <div className="bg-surface-container-low rounded-2xl rounded-tl-sm shadow-sm border border-outline-variant/20">
            <TypingIndicator />
          </div>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mb-5 flex items-center gap-2 rounded-xl bg-error-container/20 border border-error/15 px-4 py-3"
        >
          <span className="material-symbols-outlined text-error text-[17px]" aria-hidden="true">
            error
          </span>
          <p className="text-sm text-on-surface">{error}</p>
        </div>
      )}

      <div ref={messagesEndRef} />
    </div>
  );
}

export default MessageList;
