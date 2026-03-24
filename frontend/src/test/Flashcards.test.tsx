import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { Flashcards } from '../pages/Flashcards';
import { AuthProvider } from '../contexts/AuthContext';
import { api } from '../lib/api';

vi.mock('../lib/api');

const mockUser = {
  userId: '123',
  email: 'test@example.com',
  subscriptionTier: 'FREE' as const,
  storageUsed: 1000000,
  storageLimit: 100000000,
  createdAt: '2024-01-01',
};

const mockFlashcards = [
  {
    cardId: 'card1',
    question: 'What is machine learning?',
    answer: 'A subset of AI that learns from data',
    easinessFactor: 2.5,
    interval: 1,
    nextReviewTime: '2024-01-01',
  },
  {
    cardId: 'card2',
    question: 'What is deep learning?',
    answer: 'A subset of ML using neural networks',
    easinessFactor: 2.3,
    interval: 3,
    nextReviewTime: '2024-01-01',
  },
];

const renderFlashcards = () => {
  return render(
    <BrowserRouter>
      <AuthProvider>
        <Flashcards />
      </AuthProvider>
    </BrowserRouter>
  );
};

describe('Flashcards', () => {
  beforeEach(() => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(mockUser);
  });

  it('shows empty state when no cards due', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue([]);

    renderFlashcards();

    await waitFor(() => {
      expect(screen.getByText('No cards due for review!')).toBeInTheDocument();
    });
  });

  it('displays flashcard question', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);

    renderFlashcards();

    await waitFor(() => {
      expect(screen.getByText('What is machine learning?')).toBeInTheDocument();
    });
  });

  it('shows progress indicator', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);

    renderFlashcards();

    await waitFor(() => {
      expect(screen.getByText('1 / 2')).toBeInTheDocument();
    });
  });

  it('hides answer initially', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);

    renderFlashcards();

    await waitFor(() => {
      expect(screen.queryByText('A subset of AI that learns from data')).not.toBeInTheDocument();
    });
  });

  it('shows answer when button clicked', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);

    renderFlashcards();

    await waitFor(() => {
      const showButton = screen.getByRole('button', { name: /show answer/i });
      fireEvent.click(showButton);
    });

    expect(screen.getByText('A subset of AI that learns from data')).toBeInTheDocument();
  });

  it('shows quality rating buttons after revealing answer', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);

    renderFlashcards();

    await waitFor(() => {
      const showButton = screen.getByRole('button', { name: /show answer/i });
      fireEvent.click(showButton);
    });

    expect(screen.getByText('How well did you remember?')).toBeInTheDocument();
    expect(screen.getByText('Complete blackout')).toBeInTheDocument();
    expect(screen.getByText('Perfect recall')).toBeInTheDocument();
  });

  it('displays card metadata', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);

    renderFlashcards();

    await waitFor(() => {
      expect(screen.getByText('Interval: 1 days')).toBeInTheDocument();
      expect(screen.getByText('Easiness: 2.50')).toBeInTheDocument();
    });
  });

  it('moves to next card after review', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    vi.mocked(api.reviewFlashcard).mockResolvedValue({
      message: 'Review submitted',
    });

    renderFlashcards();

    await waitFor(() => {
      const showButton = screen.getByRole('button', { name: /show answer/i });
      fireEvent.click(showButton);
    });

    const ratingButton = screen.getByText('5').closest('button');
    if (ratingButton) {
      fireEvent.click(ratingButton);
    }

    await waitFor(() => {
      expect(screen.getByText('What is deep learning?')).toBeInTheDocument();
    });
  });
});
