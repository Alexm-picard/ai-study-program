import { useState, useEffect } from 'react';
import { api } from '../lib/api';
import type { Flashcard } from '../types';
import { Layout } from '../components/Layout';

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
    } catch (err: any) {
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

      // Move to next card
      if (currentCardIndex < dueCards.length - 1) {
        setCurrentCardIndex(currentCardIndex + 1);
        setShowAnswer(false);
        setStartTime(Date.now());
      } else {
        // All cards reviewed
        setDueCards([]);
      }
    } catch (err: any) {
      setError('Failed to submit review');
    }
  };

  const currentCard = dueCards[currentCardIndex];

  if (loading) {
    return (
      <Layout>
        <div className="text-center py-8">Loading flashcards...</div>
      </Layout>
    );
  }

  if (error) {
    return (
      <Layout>
        <div className="rounded-md bg-red-50 p-4">
          <p className="text-sm text-red-800">{error}</p>
        </div>
      </Layout>
    );
  }

  if (dueCards.length === 0) {
    return (
      <Layout>
        <div className="text-center py-12">
          <h2 className="text-2xl font-bold text-gray-900 mb-4">
            No cards due for review!
          </h2>
          <p className="text-gray-600 mb-6">
            Great job! Check back later for more reviews.
          </p>
          <button
            onClick={loadDueCards}
            className="px-4 py-2 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-blue-600 hover:bg-blue-700"
          >
            Refresh
          </button>
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <div className="max-w-2xl mx-auto space-y-6">
        <div className="flex justify-between items-center">
          <h1 className="text-3xl font-bold text-gray-900">Flashcard Review</h1>
          <span className="text-sm text-gray-600">
            {currentCardIndex + 1} / {dueCards.length}
          </span>
        </div>

        {/* Progress bar */}
        <div className="w-full bg-gray-200 rounded-full h-2">
          <div
            className="bg-blue-600 h-2 rounded-full transition-all"
            style={{ width: `${((currentCardIndex + 1) / dueCards.length) * 100}%` }}
          />
        </div>

        {/* Flashcard */}
        <div className="bg-white shadow-lg rounded-lg p-8 min-h-[300px] flex flex-col justify-center">
          <div className="space-y-6">
            <div>
              <h2 className="text-sm font-medium text-gray-500 mb-2">Question</h2>
              <p className="text-xl text-gray-900">{currentCard.question}</p>
            </div>

            {showAnswer && (
              <div className="border-t pt-6">
                <h2 className="text-sm font-medium text-gray-500 mb-2">Answer</h2>
                <p className="text-xl text-gray-900">{currentCard.answer}</p>
              </div>
            )}
          </div>
        </div>

        {/* Controls */}
        {!showAnswer ? (
          <button
            onClick={() => setShowAnswer(true)}
            className="w-full py-3 px-4 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
          >
            Show Answer
          </button>
        ) : (
          <div className="space-y-4">
            <p className="text-center text-sm text-gray-600">
              How well did you remember?
            </p>
            <div className="grid grid-cols-3 gap-3">
              <button
                onClick={() => handleReview(0)}
                className="py-3 px-4 border border-gray-300 rounded-md text-sm font-medium text-gray-700 bg-white hover:bg-gray-50"
              >
                <div className="font-bold">0</div>
                <div className="text-xs">Complete blackout</div>
              </button>
              <button
                onClick={() => handleReview(1)}
                className="py-3 px-4 border border-gray-300 rounded-md text-sm font-medium text-gray-700 bg-white hover:bg-gray-50"
              >
                <div className="font-bold">1</div>
                <div className="text-xs">Incorrect, remembered</div>
              </button>
              <button
                onClick={() => handleReview(2)}
                className="py-3 px-4 border border-gray-300 rounded-md text-sm font-medium text-gray-700 bg-white hover:bg-gray-50"
              >
                <div className="font-bold">2</div>
                <div className="text-xs">Incorrect, easy recall</div>
              </button>
              <button
                onClick={() => handleReview(3)}
                className="py-3 px-4 border border-yellow-300 rounded-md text-sm font-medium text-gray-700 bg-yellow-50 hover:bg-yellow-100"
              >
                <div className="font-bold">3</div>
                <div className="text-xs">Correct, difficult</div>
              </button>
              <button
                onClick={() => handleReview(4)}
                className="py-3 px-4 border border-green-300 rounded-md text-sm font-medium text-gray-700 bg-green-50 hover:bg-green-100"
              >
                <div className="font-bold">4</div>
                <div className="text-xs">Correct, hesitation</div>
              </button>
              <button
                onClick={() => handleReview(5)}
                className="py-3 px-4 border border-green-300 rounded-md text-sm font-medium text-white bg-green-600 hover:bg-green-700"
              >
                <div className="font-bold">5</div>
                <div className="text-xs">Perfect recall</div>
              </button>
            </div>
          </div>
        )}

        {/* Card info */}
        <div className="text-center text-sm text-gray-500">
          <p>Interval: {currentCard.interval} days</p>
          <p>Easiness: {currentCard.easinessFactor.toFixed(2)}</p>
        </div>
      </div>
    </Layout>
  );
};
