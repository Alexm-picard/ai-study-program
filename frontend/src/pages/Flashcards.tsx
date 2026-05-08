import { useState, useEffect, useCallback, useRef } from 'react';
import type { CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import type { Flashcard } from '../types';
import { Layout } from '../components/Layout';

// ── Retro index card style ─────────────────────────────────────────────────

// Theme-aware index card. Bg + border + rule + margin all flip with the
// .dark class so the card surface and the text on it stay legible in
// both modes (was hardcoded #fffef8 white, which produced cream-on-
// white in dark mode once retro-ink reversed).
const indexCardStyle: CSSProperties = {
  backgroundColor: 'var(--retro-cream)',
  border: '1px solid var(--retro-tan)',
  borderRadius: 3,
  backgroundImage: [
    'repeating-linear-gradient(to bottom, transparent 0px, transparent 27px, var(--retro-rule-line) 27px, var(--retro-rule-line) 28px)',
    'linear-gradient(to right, transparent 47px, var(--retro-rule-margin) 47px, var(--retro-rule-margin) 48px, transparent 48px)',
  ].join(', '),
  boxShadow: '2px 3px 8px rgba(0,0,0,0.1)',
};

// SM-2 quality → 4-button UX
const REVIEW_OPTIONS = [
  {
    quality: 0,
    label: 'Again',
    sublabel: 'Forgot completely',
    className:
      'bg-error-container text-error border-error/30 hover:bg-error/15 active:scale-[0.97]',
    key: '1',
  },
  {
    quality: 2,
    label: 'Hard',
    sublabel: 'With difficulty',
    className:
      'bg-warning-container text-on-warning-container border-warning/25 hover:bg-warning/15 active:scale-[0.97]',
    key: '2',
  },
  {
    quality: 4,
    label: 'Good',
    sublabel: 'Remembered',
    className:
      'bg-tertiary-container text-on-tertiary-container border-tertiary/30 hover:bg-tertiary/15 active:scale-[0.97]',
    key: '3',
  },
  {
    quality: 5,
    label: 'Easy',
    sublabel: 'Perfect recall',
    className:
      'bg-primary/10 text-primary border-primary/25 hover:bg-primary/20 active:scale-[0.97]',
    key: '4',
  },
];

export const Flashcards = () => {
  const queryClient = useQueryClient();
  const [currentCardIndex, setCurrentCardIndex] = useState(0);
  const [showAnswer, setShowAnswer] = useState(false);
  const [startTime, setStartTime] = useState<number>(Date.now());
  const [sessionCount, setSessionCount] = useState(0); // cards reviewed in this session
  const [sessionDone, setSessionDone] = useState(false);
  const cardContainerRef = useRef<HTMLDivElement>(null);

  const {
    data: dueCards = [],
    isLoading: loading,
    isError,
    refetch,
  } = useQuery<Flashcard[]>({
    queryKey: ['flashcards', 'due', 20],
    queryFn: () => api.getDueFlashcards(20),
  });

  // Reset session state whenever a *new* batch of cards lands.
  // Depending on `dueCards.length` misses the "same count, different ids"
  // case that happens after reviewing the last card in a batch. Using the
  // leading card's id as a batch marker catches that correctly.
  const firstCardId = dueCards[0]?.cardId ?? null;
  const previousBatchKey = useRef<string | null>(null);
  useEffect(() => {
    if (loading || dueCards.length === 0) return;
    if (previousBatchKey.current === firstCardId) return;
    previousBatchKey.current = firstCardId;
    setCurrentCardIndex(0);
    setShowAnswer(false);
    setStartTime(Date.now());
    setSessionDone(false);
  }, [loading, firstCardId, dueCards.length]);

  // Move focus to the card container whenever the current card changes
  useEffect(() => {
    cardContainerRef.current?.focus();
  }, [currentCardIndex]);

  const reviewMutation = useMutation({
    mutationFn: ({
      cardId,
      quality,
      responseTime,
    }: {
      cardId: string;
      quality: number;
      responseTime: number;
    }) => api.reviewFlashcard(cardId, { quality, responseTime }),
    onSuccess: () => {
      // Invalidate the due-cards query so the next refetch gets fresh SRS data
      void queryClient.invalidateQueries({ queryKey: ['flashcards', 'due'] });
      // Also invalidate the home page due-count query
      void queryClient.invalidateQueries({ queryKey: ['flashcards'] });
    },
  });

  const [reviewError, setReviewError] = useState('');
  // Prevent rapid double-submit: if the user mashes the same quality key
  // before the mutation settles, they'd otherwise score the same card
  // twice. Ref guard is cheap and avoids an extra re-render.
  const submittingRef = useRef(false);

  const handleReview = useCallback(
    async (quality: number) => {
      if (submittingRef.current) return;
      // Resolve the current card from the latest state snapshot, not from a
      // closure over `currentCardIndex`. This keeps the scoring correct even
      // if React has batched pending index updates.
      const indexNow = currentCardIndex;
      if (indexNow >= dueCards.length) return;
      const currentCard = dueCards[indexNow];
      if (!currentCard) return;
      const responseTime = Math.floor((Date.now() - startTime) / 1000);
      setReviewError('');
      submittingRef.current = true;
      try {
        await reviewMutation.mutateAsync({ cardId: currentCard.cardId, quality, responseTime });
        setSessionCount((c) => c + 1);
        setCurrentCardIndex((i) => {
          if (i < dueCards.length - 1) {
            setShowAnswer(false);
            setStartTime(Date.now());
            return i + 1;
          }
          setSessionDone(true);
          return i;
        });
      } catch {
        setReviewError('Failed to submit review');
      } finally {
        submittingRef.current = false;
      }
    },
    [currentCardIndex, dueCards, startTime, reviewMutation],
  );

  // Keyboard shortcuts
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.key === ' ' || e.key === 'Enter') {
        e.preventDefault();
        if (!showAnswer) setShowAnswer(true);
      }
      if (showAnswer) {
        const opt = REVIEW_OPTIONS.find((o) => o.key === e.key);
        if (opt) void handleReview(opt.quality);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [showAnswer, handleReview]);

  const handleRefresh = useCallback(() => {
    setSessionCount(0);
    setCurrentCardIndex(0);
    setShowAnswer(false);
    setSessionDone(false);
    void refetch();
  }, [refetch]);

  const currentCard = dueCards[currentCardIndex];
  const totalCards = dueCards.length + sessionCount;
  const progress = totalCards > 0 ? (sessionCount / totalCards) * 100 : 0;
  // Early-return guard so every subsequent reference to ``currentCard`` is
  // non-nullable for TypeScript. The sessionDone render path below covers
  // the empty state; this branch only fires while we're mid-session.

  if (loading) {
    return (
      <Layout>
        <div className="max-w-2xl mx-auto">
          <div className="mb-8">
            <p className="page-eyebrow">Spaced Repetition</p>
            <h1 className="page-title">Flashcards</h1>
          </div>
          <div className="flex flex-col items-center justify-center py-24">
            <div className="spinner w-8 h-8" />
            <p className="text-sm text-on-surface-variant mt-4">Loading flashcards…</p>
          </div>
        </div>
      </Layout>
    );
  }

  if (isError || reviewError) {
    return (
      <Layout>
        <div className="max-w-2xl mx-auto">
          <div className="mb-8">
            <p className="page-eyebrow">Spaced Repetition</p>
            <h1 className="page-title">Flashcards</h1>
          </div>
          <div className="flex items-center gap-2.5 rounded-xl bg-error-container/20 border border-error/15 px-4 py-3 text-sm text-on-surface">
            <span className="material-symbols-outlined text-error text-[17px]">error</span>
            {reviewError || 'Failed to load flashcards'}
          </div>
        </div>
      </Layout>
    );
  }

  // Session complete
  if (dueCards.length === 0 || sessionDone) {
    return (
      <Layout>
        <div className="max-w-2xl mx-auto">
          <div className="mb-8">
            <p className="page-eyebrow">Spaced Repetition</p>
            <h1 className="page-title">Flashcards</h1>
          </div>
          <div className="p-12 text-center" style={indexCardStyle}>
            <div className="w-20 h-20 rounded-2xl bg-tertiary-container flex items-center justify-center mx-auto mb-5">
              <span
                className="material-symbols-outlined text-tertiary text-4xl"
                style={{ fontVariationSettings: "'FILL' 1" }}
              >
                check_circle
              </span>
            </div>
            <h2 className="text-2xl font-bold text-on-surface mb-2">
              {sessionCount > 0 ? 'Session complete!' : 'All caught up!'}
            </h2>
            {sessionCount > 0 && (
              <p className="text-sm text-on-surface-variant mb-2">
                You reviewed{' '}
                <span className="font-semibold text-on-surface">
                  {sessionCount} card{sessionCount !== 1 ? 's' : ''}
                </span>{' '}
                in this session.
              </p>
            )}
            <p className="text-sm text-on-surface-variant leading-relaxed mb-8 max-w-xs mx-auto">
              {sessionCount > 0
                ? 'Great work! Your spaced repetition schedule has been updated.'
                : 'No cards are due right now. Come back later or generate new ones from your study sessions.'}
            </p>
            <div className="flex items-center justify-center gap-3 flex-wrap">
              <button onClick={handleRefresh} className="btn btn-primary btn-md">
                <span className="material-symbols-outlined text-[17px]">refresh</span>
                Refresh
              </button>
              <Link to="/study?mode=generate" className="btn btn-secondary btn-md">
                <span className="material-symbols-outlined text-[17px]">style</span>
                Generate Cards
              </Link>
            </div>
          </div>
        </div>
      </Layout>
    );
  }

  const remaining = dueCards.length - currentCardIndex;

  // Narrowing guard — the ``sessionDone`` branch above covers the
  // legitimately-empty case; reaching this point with no card is a
  // programmer bug rather than a user-visible state, so fail loud-ish
  // with a retry CTA rather than crash.
  if (!currentCard) {
    return (
      <Layout>
        <div className="max-w-2xl mx-auto text-center py-16">
          <p className="text-sm text-on-surface-variant mb-4">Couldn't load the next flashcard.</p>
          <button onClick={handleRefresh} className="btn btn-primary btn-md">
            Try again
          </button>
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="max-w-2xl mx-auto">
        {/* Header */}
        <div className="mb-8 flex items-start justify-between gap-4">
          <div>
            <p className="page-eyebrow">Spaced Repetition</p>
            <h1 className="page-title">Flashcards</h1>
          </div>
          <div className="flex items-center gap-2 text-sm text-on-surface-variant mt-1">
            <span className="text-xs font-semibold text-primary bg-primary/10 px-3 py-1.5 rounded-full">
              {remaining} remaining
            </span>
          </div>
        </div>

        {/* Progress bar */}
        <div className="mb-7">
          <div className="flex items-center justify-between text-xs text-on-surface-variant mb-2">
            <span className="font-medium">{sessionCount} reviewed</span>
            <span>{Math.round(progress)}% complete</span>
          </div>
          <div
            className="w-full rounded-full h-2 overflow-hidden"
            style={{ backgroundColor: '#e5e0cc' }}
          >
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{ width: `${progress}%`, backgroundColor: 'var(--retro-navy)' }}
            />
          </div>
        </div>

        {/* Card — uses flip animation */}
        <div
          ref={cardContainerRef}
          role="region"
          aria-label="Flashcard"
          tabIndex={-1}
          className="flip-card mb-5 focus:outline-none"
          style={{ height: 300 }}
        >
          <div
            className={`flip-card-inner ${showAnswer ? 'flipped' : ''}`}
            aria-live="polite"
            aria-atomic="true"
          >
            {/* Front — question.
                ``sticky-peel`` removed: the rotateX animation shrunk the
                card's hit box, sliding it out from under the cursor,
                which dropped :hover, snapped the card back, and looped —
                producing visible jitter even with the cursor stationary.
                The flip-on-reveal is the primary interaction; the peel
                effect was decorative and not worth the regression. */}
            <div
              className="flip-card-front flex flex-col justify-center px-10 py-8"
              style={indexCardStyle}
            >
              <p className="text-[10px] font-bold uppercase tracking-widest mb-4 retro-label">
                Question
              </p>
              <p className="text-xl leading-relaxed retro-heading">{currentCard.question}</p>
              <p className="text-xs mt-auto pt-6 text-center retro-label" style={{ opacity: 0.5 }}>
                Press Space or Enter to reveal answer
              </p>
            </div>

            {/* Back — answer */}
            <div
              className="flip-card-back flex flex-col justify-center px-10 py-8"
              style={{ ...indexCardStyle, border: '1px solid rgba(26,58,92,0.3)' }}
            >
              <div>
                <p className="text-[10px] font-bold uppercase tracking-widest mb-4 retro-label">
                  Question
                </p>
                <p className="text-base leading-relaxed mb-6 retro-label">{currentCard.question}</p>
                <div className="pt-5" style={{ borderTop: '1px solid rgba(212,205,184,0.4)' }}>
                  <p
                    className="text-[10px] font-bold uppercase tracking-widest mb-3"
                    style={{ color: 'var(--retro-navy)', fontFamily: "'Patrick Hand', cursive" }}
                  >
                    Answer
                  </p>
                  <p className="text-xl leading-relaxed retro-heading">{currentCard.answer}</p>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Card meta */}
        <div className="flex items-center justify-center gap-5 mb-6">
          <span className="text-xs text-on-surface-variant">
            Interval: <span className="font-semibold text-on-surface">{currentCard.interval}d</span>
          </span>
          <span className="w-px h-3 bg-outline-variant" />
          <span className="text-xs text-on-surface-variant">
            Ease:{' '}
            <span className="font-semibold text-on-surface">
              {currentCard.easinessFactor.toFixed(2)}
            </span>
          </span>
          <span className="w-px h-3 bg-outline-variant" />
          <span className="text-xs text-on-surface-variant">
            Card {currentCardIndex + 1}/{dueCards.length}
          </span>
        </div>

        {/* Controls */}
        {!showAnswer ? (
          <button
            onClick={() => setShowAnswer(true)}
            className="w-full btn btn-primary"
            style={{ padding: '0.875rem 1.5rem', fontSize: '0.9375rem' }}
          >
            <span className="material-symbols-outlined text-[18px]">visibility</span>
            Reveal Answer
          </button>
        ) : (
          <div>
            <p className="text-center text-xs font-semibold uppercase tracking-wider text-on-surface-variant mb-4">
              How well did you remember?
              <span className="ml-2 opacity-50">(1–4)</span>
            </p>
            <div className="grid grid-cols-4 gap-2">
              {REVIEW_OPTIONS.map(({ quality, label, sublabel, className, key }) => (
                <button
                  key={quality}
                  onClick={() => void handleReview(quality)}
                  className={`py-3.5 px-2 border rounded-xl transition-all active:scale-[0.97] flex flex-col items-center gap-0.5 ${className}`}
                >
                  <span className="text-[10px] font-bold text-on-surface-variant/60 mb-0.5">
                    [{key}]
                  </span>
                  <p className="text-sm font-bold">{label}</p>
                  <p className="text-xs opacity-60">{sublabel}</p>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
};
