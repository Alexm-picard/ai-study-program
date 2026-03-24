import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { Study } from '../pages/Study';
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

const mockQueryResponse = {
  answer: 'This is a test answer',
  sourceChunks: [
    {
      chunkId: 'chunk1',
      content: 'Test content',
      documentTitle: 'Test Doc',
      similarity: 0.95,
    },
  ],
  followUpQuestions: ['What is the next step?'],
  generatedFlashcards: [
    {
      cardId: 'card1',
      question: 'Test question?',
      answer: 'Test answer',
      easinessFactor: 2.5,
      interval: 1,
      nextReviewTime: '2024-01-02',
    },
  ],
  confidence: 0.9,
};

const renderStudy = () => {
  return render(
    <BrowserRouter>
      <AuthProvider>
        <Study />
      </AuthProvider>
    </BrowserRouter>
  );
};

describe('Study', () => {
  beforeEach(() => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(mockUser);
  });

  it('renders study session page', () => {
    renderStudy();

    expect(screen.getByText('Study Session')).toBeInTheDocument();
    expect(screen.getByLabelText('Tutoring Mode')).toBeInTheDocument();
    expect(screen.getByLabelText('Your Question')).toBeInTheDocument();
  });

  it('allows selecting tutoring mode', () => {
    renderStudy();

    const select = screen.getByLabelText('Tutoring Mode') as HTMLSelectElement;
    fireEvent.change(select, { target: { value: 'SOCRATIC_QUESTIONING' } });

    expect(select.value).toBe('SOCRATIC_QUESTIONING');
  });

  it('allows typing question', () => {
    renderStudy();

    const textarea = screen.getByLabelText('Your Question') as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'What is machine learning?' } });

    expect(textarea.value).toBe('What is machine learning?');
  });

  it('shows character count', () => {
    renderStudy();

    const textarea = screen.getByLabelText('Your Question') as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Test' } });

    expect(screen.getByText('4/1000 characters')).toBeInTheDocument();
  });

  it('disables submit button when question is empty', () => {
    renderStudy();

    const button = screen.getByRole('button', { name: /ask question/i });
    expect(button).toBeDisabled();
  });

  it('enables submit button when question is entered', () => {
    renderStudy();

    const textarea = screen.getByLabelText('Your Question') as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Test question' } });

    const button = screen.getByRole('button', { name: /ask question/i });
    expect(button).not.toBeDisabled();
  });

  it('displays answer after submission', async () => {
    vi.mocked(api.query).mockResolvedValue(mockQueryResponse);

    renderStudy();

    const textarea = screen.getByLabelText('Your Question') as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Test question' } });

    const button = screen.getByRole('button', { name: /ask question/i });
    fireEvent.click(button);

    await waitFor(() => {
      expect(screen.getByText('Answer')).toBeInTheDocument();
      expect(screen.getByText('This is a test answer')).toBeInTheDocument();
    });
  });

  it('displays source chunks', async () => {
    vi.mocked(api.query).mockResolvedValue(mockQueryResponse);

    renderStudy();

    const textarea = screen.getByLabelText('Your Question') as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Test question' } });

    const button = screen.getByRole('button', { name: /ask question/i });
    fireEvent.click(button);

    await waitFor(() => {
      expect(screen.getByText('Sources')).toBeInTheDocument();
      expect(screen.getByText('Test content')).toBeInTheDocument();
    });
  });

  it('displays generated flashcards', async () => {
    vi.mocked(api.query).mockResolvedValue(mockQueryResponse);

    renderStudy();

    const textarea = screen.getByLabelText('Your Question') as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Test question' } });

    const button = screen.getByRole('button', { name: /ask question/i });
    fireEvent.click(button);

    await waitFor(() => {
      expect(screen.getByText('Generated Flashcards')).toBeInTheDocument();
      expect(screen.getByText(/Test question\?/)).toBeInTheDocument();
    });
  });
});
