import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Flashcards } from '../pages/Flashcards';
import { AuthProvider } from '../contexts/AuthContext';
import { api } from '../lib/api';

vi.mock('../lib/api', () => ({
  api: {
    setTokenGetter: vi.fn(),
    getDueFlashcards: vi.fn(),
    reviewFlashcard: vi.fn(),
  },
}));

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
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Flashcards />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>,
  );
};

describe('Flashcards', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('shows empty state when no cards due', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue([]);
    renderFlashcards();
    await waitFor(() => {
      expect(screen.getByText(/No cards are due right now/i)).toBeInTheDocument();
    });
  });

  it('displays flashcard question', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    renderFlashcards();
    await waitFor(() => {
      // The flip card renders both sides in DOM; use getAllByText and assert at least one
      expect(screen.getAllByText('What is machine learning?').length).toBeGreaterThan(0);
    });
  });

  it('shows card count indicator', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    renderFlashcards();
    await waitFor(() => {
      expect(screen.getByText('Card 1/2')).toBeInTheDocument();
    });
  });

  it('shows Reveal Answer button before answer is shown', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    renderFlashcards();
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Reveal Answer/i })).toBeInTheDocument();
    });
  });

  it('shows answer after clicking Reveal Answer', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    renderFlashcards();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Reveal Answer/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Reveal Answer/i }));

    await waitFor(() => {
      expect(screen.getByText('A subset of AI that learns from data')).toBeInTheDocument();
    });
  });

  it('shows quality rating buttons after revealing answer', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    renderFlashcards();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Reveal Answer/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Reveal Answer/i }));

    await waitFor(() => {
      expect(screen.getByText(/How well did you remember/i)).toBeInTheDocument();
    });
  });

  it('displays card metadata', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    renderFlashcards();
    await waitFor(() => {
      expect(screen.getByText('1d')).toBeInTheDocument();
      expect(screen.getByText('2.50')).toBeInTheDocument();
    });
  });

  it('moves to next card after submitting a review', async () => {
    vi.mocked(api.getDueFlashcards).mockResolvedValue(mockFlashcards);
    vi.mocked(api.reviewFlashcard).mockResolvedValue({ message: 'Review submitted' });

    renderFlashcards();

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Reveal Answer/i })).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Reveal Answer/i }));

    await waitFor(() => {
      expect(screen.getByText(/How well did you remember/i)).toBeInTheDocument();
    });

    // Click the "Easy" rating button (quality 5) — text is split across spans
    const easyButton = screen.getAllByRole('button').find((b) => b.textContent?.includes('Easy'));
    if (easyButton) fireEvent.click(easyButton);

    await waitFor(() => {
      expect(screen.getAllByText('What is deep learning?').length).toBeGreaterThan(0);
    });
  });
});
