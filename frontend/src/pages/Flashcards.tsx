import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../lib/api';
import type { Flashcard } from '../types';
import { Layout } from '../components/Layout';

// SM-2 quality → simplified 4-button UX
const REVIEW_OPTIONS = [
  { quality: 0, label: 'Again',  sublabel: 'Forgot',     className: 'bg-red-50 text-red-700 border-red-200 hover:bg-red-100 dark:bg-red-950/30 dark:text-red-400 dark:border-red-900/40' },
  { quality: 2, label: 'Hard',   sublabel: 'Difficult',  className: 'bg-amber-50 text-amber-700 border-amber-200 hover:bg-amber-100 dark:bg-amber-950/30 dark:text-amber-400 dark:border-amber-900/40' },
  { quality: 4, label: 'Good',   sublabel: 'Remembered', className: 'bg-green-50 text-green-700 border-green-200 hover:bg-green-100 dark:bg-green-950/30 dark:text-green-400 dark:border-green-900/40' },
  { quality: 5, label: 'Easy',   sublabel: 'Perfect',    className: 'bg-primary/10 text-primary border-primary/20 hover:bg-primary/20' },
];

export const Flashcards = () => {
  const [dueCards, setDueCards] = useState<Flashcard[]>([]);
  const [currentCardIndex, setCurrentCardIndex] = useState(0);
  const [showAnswer, setShowAnswer] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [startTime, setStartTime] = useState<number>(Date.now());

  useEffect(() => {
    loadDueCards();
  }, []);

  const loadDueCards = async () => {
    setLoading(true);
    try {
      const cards = await api.getDueFlashcards(20);
      setDueCards(cards);
      setCurrentCardIndex(0);
      setShowAnswer(false);
      setStartTime(Date.now());
    } catch {
      setError('Failed to load flashcards');
    } finally {
      setLoading(false);
    }
  };

  const handleReview = async (quality: number) => {
    if (currentCardIndex >= dueCards.length) return;
    const currentCard = dueCards[currentCardIndex];
    const responseTime = Math.floor((Date.now() - startTime) / 1000);
    try {
      await api.reviewFlashcard(currentCard.cardId, { quality, responseTime });
      if (currentCardIndex < dueCards.length - 1) {
        setCurrentCardIndex(currentCardIndex + 1);
        setShowAnswer(false);
        setStartTime(Date.now());
      } else {
        setDueCards([]);
      }
    } catch {
      setError('Failed to submit review');
    }
  };

  const currentCard = dueCards[currentCardIndex];
  const progress = dueCards.length > 0 ? (currentCardIndex / dueCards.length) * 100 : 0;

  if (loading) {
    return (
      <Layout>
        <div className="max-w-2xl mx-auto">
          <header className="mb-10">
            <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Spaced Repetition</p>
            <h2 className="font-newsreader text-4xl font-bold text-on-surface">Flashcards</h2>
          </header>
          <div className="flex flex-col items-center justify-center py-24">
            <span className="material-symbols-outlined text-4xl text-on-surface-variant animate-spin">progress_activity</span>
            <p className="text-sm text-on-surface-variant font-inter mt-3">Loading flashcards…</p>
          </div>
        </div>
      </Layout>
    );
  }

  if (error) {
    return (
      <Layout>
        <div className="max-w-2xl mx-auto">
          <header className="mb-10">
            <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Spaced Repetition</p>
            <h2 className="font-newsreader text-4xl font-bold text-on-surface">Flashcards</h2>
          </header>
          <div className="flex items-center gap-2 rounded-xl bg-error-container/30 border border-error/20 px-4 py-3 font-inter text-sm text-on-error-container">
            <span className="material-symbols-outlined text-[18px]">error</span>
            {error}
          </div>
        </div>
      </Layout>
    );
  }

  if (dueCards.length === 0) {
    return (
      <Layout>
        <div className="max-w-2xl mx-auto">
          <header className="mb-10">
            <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Spaced Repetition</p>
            <h2 className="font-newsreader text-4xl font-bold text-on-surface">Flashcards</h2>
          </header>
          <div className="bg-surface-container-low rounded-2xl border border-outline-variant/20 p-14 text-center">
            <div className="w-20 h-20 rounded-2xl bg-green-50 dark:bg-green-950/30 flex items-center justify-center mx-auto mb-5">
              <span className="material-symbols-outlined text-green-500 text-4xl">check_circle</span>
            </div>
            <h3 className="font-newsreader text-2xl font-bold text-on-surface mb-2">All caught up!</h3>
            <p className="text-sm text-on-surface-variant font-inter mb-8 max-w-xs mx-auto leading-relaxed">
              No cards are due for review right now. Check back later or upload more documents to generate new flashcards.
            </p>
            <div className="flex items-center justify-center gap-3">
              <button
                onClick={loadDueCards}
                className="inline-flex items-center gap-2 bg-primary text-on-primary px-6 py-3 rounded-xl text-sm font-bold hover:opacity-90 transition-all active:scale-[0.98]"
              >
                <span className="material-symbols-outlined text-[18px]">refresh</span>
                Refresh
              </button>
              <Link
                to="/study?mode=generate"
                className="inline-flex items-center gap-2 bg-surface-container-highest text-on-surface px-6 py-3 rounded-xl text-sm font-bold hover:bg-surface-container transition-all"
              >
                <span className="material-symbols-outlined text-[18px]">style</span>
                Generate Cards
              </Link>
            </div>
          </div>
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="max-w-2xl mx-auto">

        <header className="mb-8">
          <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Spaced Repetition</p>
          <h2 className="font-newsreader text-4xl font-bold text-on-surface">Flashcards</h2>
        </header>

        {/* Progress */}
        <div className="flex items-center justify-between mb-3">
          <span className="text-sm font-semibold text-on-surface font-inter">
            {currentCardIndex + 1}{' '}
            <span className="text-on-surface-variant font-normal">of {dueCards.length}</span>
          </span>
          <span className="text-xs font-bold text-primary bg-primary/10 px-3 py-1 rounded-full font-inter">
            {dueCards.length - currentCardIndex} remaining
          </span>
        </div>
        <div className="w-full bg-surface-container-highest rounded-full h-1.5 mb-8 overflow-hidden">
          <div
            className="bg-primary h-full rounded-full transition-all duration-500"
            style={{ width: `${progress}%` }}
          />
        </div>

        {/* Card */}
        <div className="bg-surface-container-lowest rounded-2xl border border-outline-variant/20 shadow-sm overflow-hidden mb-4 min-h-[280px] flex flex-col justify-center px-10 py-8">
          <div className="space-y-6">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant font-inter mb-3">Question</p>
              <p className="text-xl text-on-surface font-newsreader leading-relaxed">{currentCard.question}</p>
            </div>

            {showAnswer && (
              <div className="border-t border-outline-variant/30 pt-6">
                <p className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant font-inter mb-3">Answer</p>
                <p className="text-xl text-on-surface font-newsreader leading-relaxed">{currentCard.answer}</p>
              </div>
            )}
          </div>
        </div>

        {/* Card meta */}
        <div className="flex items-center gap-4 mb-6 justify-center">
          <span className="text-xs text-on-surface-variant font-inter">
            Interval: <span className="font-semibold text-on-surface">{currentCard.interval}d</span>
          </span>
          <span className="w-px h-3 bg-outline-variant" />
          <span className="text-xs text-on-surface-variant font-inter">
            Ease: <span className="font-semibold text-on-surface">{currentCard.easinessFactor.toFixed(2)}</span>
          </span>
        </div>

        {/* Controls */}
        {!showAnswer ? (
          <button
            onClick={() => setShowAnswer(true)}
            className="w-full py-3.5 px-4 bg-primary text-on-primary text-sm font-bold rounded-xl hover:opacity-90 transition-all active:scale-[0.99]"
          >
            Reveal Answer
          </button>
        ) : (
          <div>
            <p className="text-center text-xs font-bold uppercase tracking-wider text-on-surface-variant font-inter mb-4">
              How well did you remember?
            </p>
            <div className="grid grid-cols-4 gap-2">
              {REVIEW_OPTIONS.map(({ quality, label, sublabel, className }) => (
                <button
                  key={quality}
                  onClick={() => handleReview(quality)}
                  className={`py-3 px-2 border rounded-xl transition-all active:scale-[0.97] ${className}`}
                >
                  <p className="text-sm font-bold">{label}</p>
                  <p className="text-xs opacity-70 mt-0.5 font-inter">{sublabel}</p>
                </button>
              ))}
            </div>
          </div>
        )}

      </div>
    </Layout>
  );
};
