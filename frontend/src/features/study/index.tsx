import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../../lib/api';
import type { ChatMessage, GeneratedFlashcard, GapReport, DifficultyLevel } from '../../types';

// ── Types and constants ───────────────────────────────────────────────────────

export type TutoringMode =
  | 'SOCRATIC_QUESTIONING'
  | 'DIRECT_EXPLANATION'
  | 'ACTIVE_RECALL'
  | 'FLASHCARD_GENERATION';

export const TUTORING_MODE_LABELS: Record<TutoringMode, string> = {
  DIRECT_EXPLANATION: 'Direct Explanation',
  SOCRATIC_QUESTIONING: 'Socratic Questioning',
  ACTIVE_RECALL: 'Active Recall',
  FLASHCARD_GENERATION: 'Flashcard Generation',
};

export const MODE_SHORT: Record<TutoringMode, string> = {
  DIRECT_EXPLANATION: 'Direct',
  SOCRATIC_QUESTIONING: 'Socratic',
  ACTIVE_RECALL: 'Recall',
  FLASHCARD_GENERATION: 'Generate',
};

export const MODE_ICONS: Record<TutoringMode, string> = {
  DIRECT_EXPLANATION: 'school',
  SOCRATIC_QUESTIONING: 'help',
  ACTIVE_RECALL: 'psychology',
  FLASHCARD_GENERATION: 'style',
};

export const MODE_PARAM_MAP: Record<string, TutoringMode> = {
  socratic: 'SOCRATIC_QUESTIONING',
  direct: 'DIRECT_EXPLANATION',
  recall: 'ACTIVE_RECALL',
  generate: 'FLASHCARD_GENERATION',
};

// ── Sub-components ────────────────────────────────────────────────────────────

export function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 px-4 py-4">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="w-2 h-2 bg-on-surface-variant/25 rounded-full animate-bounce"
          style={{ animationDelay: `${i * 0.15}s` }}
        />
      ))}
    </div>
  );
}

export function SourcesAccordion({ chunks }: { chunks: NonNullable<ChatMessage['sourceChunks']> }) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();

  if (!chunks.length) return null;
  return (
    <div className="mt-3 pt-3 border-t border-outline-variant/25">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1.5 text-xs text-on-surface-variant hover:text-on-surface transition-colors font-medium"
      >
        <span className="material-symbols-outlined text-[14px]">
          {open ? 'expand_less' : 'expand_more'}
        </span>
        {chunks.length} source{chunks.length !== 1 ? 's' : ''}
      </button>
      {open && (
        <div className="mt-2 space-y-2">
          {chunks.map((chunk, i) => (
            <div
              key={i}
              onClick={() =>
                navigate(`/documents/${chunk.documentId}/view?chunkId=${chunk.chunkId}`)
              }
              className="border-l-2 border-primary/40 pl-3 cursor-pointer hover:bg-primary/5 rounded-r-lg transition-colors py-1"
              title="Click to view in document"
            >
              <p className="text-xs text-on-surface-variant line-clamp-3 leading-relaxed">
                {chunk.content}
              </p>
              <p className="text-xs text-primary/70 mt-0.5">
                {Math.round(chunk.similarity * 100)}% match &middot; view in document
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function FlashcardsSaver({
  flashcards,
  onSaved,
}: {
  flashcards: GeneratedFlashcard[];
  onSaved: (msg: string) => void;
}) {
  const [saved, setSaved] = useState<Set<number>>(new Set());
  const [saving, setSaving] = useState<number | null>(null);

  const save = async (card: GeneratedFlashcard, idx: number) => {
    if (saved.has(idx) || saving !== null) return;
    setSaving(idx);
    try {
      await api.createFlashcard(card.question, card.answer);
      setSaved((prev) => new Set([...prev, idx]));
      onSaved('Flashcard saved!');
    } catch {
      onSaved('Failed to save flashcard');
    } finally {
      setSaving(null);
    }
  };

  if (!flashcards.length) return null;
  return (
    <div className="mt-3 pt-3 border-t border-outline-variant/25">
      <p className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant mb-2">
        Generated Flashcards
      </p>
      <div className="space-y-2">
        {flashcards.map((card, idx) => (
          <div
            key={idx}
            className="bg-surface-container border border-outline-variant/20 rounded-xl p-3 text-xs"
          >
            <p className="font-semibold text-on-surface">Q: {card.question}</p>
            <p className="text-on-surface-variant mt-1 leading-relaxed">A: {card.answer}</p>
            <button
              onClick={() => save(card, idx)}
              disabled={saved.has(idx) || saving === idx}
              className={`mt-2 inline-flex items-center gap-1 text-xs font-semibold transition-colors disabled:opacity-50 ${
                saved.has(idx) ? 'text-tertiary' : 'text-primary hover:opacity-80'
              }`}
            >
              <span
                className="material-symbols-outlined text-[13px]"
                style={{ fontVariationSettings: saved.has(idx) ? "'FILL' 1" : "'FILL' 0" }}
              >
                {saved.has(idx) ? 'check_circle' : 'add_circle'}
              </span>
              {saved.has(idx) ? 'Saved' : saving === idx ? 'Saving…' : 'Save to deck'}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

export function MessageBubble({
  message,
  onFollowUp,
  onFlashcardSaved,
}: {
  message: ChatMessage;
  onFollowUp: (q: string) => void;
  onFlashcardSaved: (msg: string) => void;
}) {
  const isUser = message.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end mb-5">
        <div
          className="max-w-[75%] px-4 py-3 text-sm whitespace-pre-wrap leading-relaxed sticky-wiggle"
          style={{
            backgroundColor: 'var(--retro-sticky-yellow)',
            color: 'var(--retro-ink)',
            borderRadius: 2,
            boxShadow: '2px 3px 8px rgba(0,0,0,0.15)',
            transform: 'rotate(-0.5deg)',
            fontFamily: "'Patrick Hand', cursive",
          }}
        >
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start mb-5">
      <div
        className="max-w-[82%] px-4 py-3.5 text-sm"
        style={{
          backgroundColor: 'var(--retro-cream)',
          border: '1px solid var(--retro-tan)',
          borderRadius: 3,
          backgroundImage: [
            'repeating-linear-gradient(to bottom, transparent 0px, transparent 23px, var(--retro-rule-line) 23px, var(--retro-rule-line) 24px)',
          ].join(', '),
          boxShadow: '2px 3px 6px rgba(0,0,0,0.07)',
        }}
      >
        <p
          className="whitespace-pre-wrap leading-relaxed"
          style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
        >
          {message.content}
        </p>

        {message.confidence !== undefined && message.confidence > 0 && (
          <p className="mt-2 text-xs text-on-surface-variant/50">
            Confidence: {Math.round(message.confidence * 100)}%
          </p>
        )}

        {message.followUpQuestions && message.followUpQuestions.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {message.followUpQuestions.map((q, i) => (
              <button
                key={i}
                onClick={() => onFollowUp(q)}
                className="text-xs bg-surface-container border border-outline-variant/40 hover:border-primary/40 hover:text-primary rounded-full px-3 py-1 text-on-surface-variant transition-all"
              >
                {q}
              </button>
            ))}
          </div>
        )}

        {message.sourceChunks && message.sourceChunks.length > 0 && (
          <SourcesAccordion chunks={message.sourceChunks} />
        )}

        {message.generatedFlashcards && message.generatedFlashcards.length > 0 && (
          <FlashcardsSaver flashcards={message.generatedFlashcards} onSaved={onFlashcardSaved} />
        )}
      </div>
    </div>
  );
}

// ── Insights panel ────────────────────────────────────────────────────────────

export function InsightsPanel({
  difficulty,
  gapReport,
  onAskQuestion,
}: {
  difficulty: DifficultyLevel | null;
  gapReport: GapReport | null;
  onAskQuestion: (q: string) => void;
}) {
  return (
    <div
      className="w-72 flex-shrink-0 flex flex-col overflow-y-auto"
      style={{ backgroundColor: 'var(--retro-paper-dark)', borderLeft: '1px solid #d4cdb8' }}
    >
      <div className="p-4 space-y-4">
        {difficulty && (
          <div>
            <p
              className="text-xs font-bold uppercase tracking-wider mb-2"
              style={{ color: '#5c4a3a', fontFamily: "'Patrick Hand', cursive" }}
            >
              Tutoring Level
            </p>
            <div className="flex items-center gap-2">
              <span
                className="px-2.5 py-1 rounded-full text-xs font-bold uppercase"
                style={{
                  backgroundColor:
                    difficulty.level === 'advanced'
                      ? 'rgba(22,163,74,0.15)'
                      : difficulty.level === 'beginner'
                        ? 'rgba(234,179,8,0.15)'
                        : 'rgba(59,130,246,0.15)',
                  color:
                    difficulty.level === 'advanced'
                      ? '#166534'
                      : difficulty.level === 'beginner'
                        ? '#854d0e'
                        : '#1e40af',
                  fontFamily: "'Patrick Hand', cursive",
                }}
              >
                {difficulty.level}
              </span>
              <span className="text-xs text-on-surface-variant">
                EF avg {difficulty.avgEasinessFactor.toFixed(2)}
              </span>
            </div>
            <p className="text-xs text-on-surface-variant mt-1.5 leading-relaxed">
              {difficulty.level === 'beginner' &&
                'Explanations use simple language and concrete examples.'}
              {difficulty.level === 'intermediate' &&
                'Explanations introduce terminology with brief definitions.'}
              {difficulty.level === 'advanced' &&
                'Explanations assume domain familiarity and favour depth.'}
            </p>
            {difficulty.reviewedCards < 5 && (
              <p className="text-xs mt-1" style={{ color: '#92400e' }}>
                Review {5 - difficulty.reviewedCards} more flashcards to calibrate your level.
              </p>
            )}
          </div>
        )}

        {difficulty && gapReport && (
          <div style={{ height: 1, backgroundColor: 'var(--retro-tan)' }} />
        )}

        {gapReport && (
          <div>
            <p
              className="text-xs font-bold uppercase tracking-wider mb-2"
              style={{ color: '#5c4a3a', fontFamily: "'Patrick Hand', cursive" }}
            >
              Knowledge Gaps
            </p>
            {gapReport.totalCardsAnalyzed === 0 ? (
              <p className="text-xs text-on-surface-variant leading-relaxed">
                No flashcard data yet. Review cards to see where you're struggling.
              </p>
            ) : gapReport.weakTopics.length === 0 ? (
              <div className="flex items-center gap-2">
                <span
                  className="material-symbols-outlined text-[16px]"
                  style={{ color: '#166534' }}
                >
                  check_circle
                </span>
                <p className="text-xs" style={{ color: '#166534' }}>
                  No weak areas detected!
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                <p className="text-xs text-on-surface-variant">
                  {gapReport.strugglingCardCount} of {gapReport.totalCardsAnalyzed} cards below
                  threshold
                </p>
                {gapReport.weakTopics.map((topic, i) => (
                  <div
                    key={i}
                    className="rounded-lg p-3"
                    style={{
                      backgroundColor: 'rgba(220,38,38,0.06)',
                      border: '1px solid rgba(220,38,38,0.15)',
                    }}
                  >
                    <p
                      className="text-xs font-semibold truncate mb-1"
                      style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
                      title={topic.documentTitle}
                    >
                      {topic.documentTitle}
                    </p>
                    <p className="text-xs text-on-surface-variant mb-2">
                      {topic.cardCount} cards · EF {topic.avgEasinessFactor.toFixed(2)}
                    </p>
                    {topic.sampleQuestions.slice(0, 2).map((q, j) => (
                      <button
                        key={j}
                        onClick={() => onAskQuestion(q)}
                        className="block w-full text-left text-xs mt-1 px-2 py-1.5 rounded-md transition-colors hover:bg-primary/5"
                        style={{
                          color: 'var(--retro-navy)',
                          fontFamily: "'Patrick Hand', cursive",
                          border: '1px dashed #d4cdb8',
                        }}
                        title="Click to ask this question"
                      >
                        {q.length > 60 ? q.slice(0, 60) + '…' : q}
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
