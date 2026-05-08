import { type KeyboardEvent, type RefObject } from 'react';
import { TUTORING_MODE_LABELS, type TutoringMode } from './index';

/**
 * Sticky composer at the bottom of the Study page.
 *
 * Pure presentational — the parent owns the input value and the send
 * handler. Renders the textarea, character counter, and send button.
 */

export interface ChatComposerProps {
  value: string;
  onChange: (next: string) => void;
  onSend: () => void;
  tutoringMode: TutoringMode;
  loading: boolean;
  textareaRef?: RefObject<HTMLTextAreaElement | null>;
}

const MAX_LEN = 1000;

export function ChatComposer({
  value,
  onChange,
  onSend,
  tutoringMode,
  loading,
  textareaRef,
}: ChatComposerProps) {
  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      onSend();
    }
  };

  const disabled = loading || !value.trim();

  return (
    <div
      className="flex-shrink-0 p-4"
      style={{
        borderTop: '1px solid var(--retro-rule-line)',
        backgroundColor: 'var(--retro-cream)',
        backgroundImage:
          'repeating-linear-gradient(to bottom, transparent 0px, transparent 31px, var(--retro-rule-line) 31px, var(--retro-rule-line) 32px)',
      }}
    >
      <div className="max-w-4xl mx-auto">
        <div
          className="flex items-end gap-3 p-3 transition-all"
          style={{
            backgroundColor: 'var(--retro-cream)',
            border: '1px solid var(--retro-tan)',
            borderRadius: 3,
            boxShadow: '2px 3px 6px rgba(0,0,0,0.07)',
          }}
        >
          <textarea
            id="chat-message"
            name="chat-message"
            ref={textareaRef}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={`Ask about your study materials… (${TUTORING_MODE_LABELS[tutoringMode]} mode)`}
            disabled={loading}
            rows={2}
            maxLength={MAX_LEN}
            aria-label="Chat message"
            className="flex-1 resize-none bg-transparent text-sm focus:outline-none disabled:opacity-50 leading-relaxed"
            style={{
              color: 'var(--retro-ink)',
              fontFamily: "'Patrick Hand', cursive",
              minHeight: '48px',
              maxHeight: '144px',
            }}
          />
          <div className="flex items-center gap-2 flex-shrink-0">
            <span
              aria-live="polite"
              className={`text-xs pointer-events-none ${
                value.length >= MAX_LEN - 50 ? 'text-error' : 'text-on-surface-variant/40'
              }`}
            >
              {value.length}/{MAX_LEN}
            </span>
            <button
              onClick={onSend}
              disabled={disabled}
              className="p-2.5 bg-primary hover:opacity-90 text-on-primary rounded-xl disabled:opacity-40 transition-all active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
              aria-label="Send message"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="currentColor"
                className="w-4 h-4"
                aria-hidden="true"
              >
                <path d="M3.478 2.405a.75.75 0 00-.926.94l2.432 7.905H13.5a.75.75 0 010 1.5H4.984l-2.432 7.905a.75.75 0 00.926.94 60.519 60.519 0 0018.445-8.986.75.75 0 000-1.218A60.517 60.517 0 003.478 2.405z" />
              </svg>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default ChatComposer;
