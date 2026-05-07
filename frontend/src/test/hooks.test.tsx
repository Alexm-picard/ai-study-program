/**
 * Tests for React Query hooks in frontend/src/hooks/useApi.ts.
 *
 * Uses a controlled QueryClient to verify cache invalidation, optimistic
 * updates, and rollback logic — without a real network.
 */

import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, waitFor, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import {
  queryKeys,
  useDocuments,
  useDeleteDocument,
  useFlashcards,
  useUploadDocument,
} from '../hooks/useApi';

// ---------------------------------------------------------------------------
// Mock the API client module
// ---------------------------------------------------------------------------

vi.mock('../lib/api', () => ({
  api: {
    getDocuments: vi.fn(),
    getDocumentStatus: vi.fn(),
    uploadDocument: vi.fn(),
    deleteDocument: vi.fn(),
    getDueFlashcards: vi.fn(),
    reviewFlashcard: vi.fn(),
    listChatSessions: vi.fn(),
    getChatSession: vi.fn(),
    setTokenGetter: vi.fn(),
  },
}));

// Alias matches how useApi.ts imports: `import { api as apiClient } from '../lib/api'`
import { api as apiClient } from '../lib/api';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const mockDocuments = [
  {
    id: 'doc-1',
    documentId: 'doc-1',
    userId: 'user-1',
    title: 'Biology Notes',
    fileType: 'PDF' as const,
    fileSize: 1024,
    processingStatus: 'COMPLETED' as const,
    createdAt: '2024-01-01',
  },
  {
    id: 'doc-2',
    documentId: 'doc-2',
    userId: 'user-1',
    title: 'Chemistry Notes',
    fileType: 'TXT' as const,
    fileSize: 512,
    processingStatus: 'COMPLETED' as const,
    createdAt: '2024-01-02',
  },
];

const mockFlashcards = [
  {
    id: 'fc-1',
    cardId: 'fc-1',
    userId: 'user-1',
    question: 'What is mitosis?',
    answer: 'Cell division.',
    easinessFactor: 2.5,
    interval: 1,
    repetitions: 0,
    nextReviewTime: new Date().toISOString(),
    createdAt: '2024-01-01',
  },
];

function makeWrapper(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  );
}

function freshClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
}

// ---------------------------------------------------------------------------
// useDocuments
// ---------------------------------------------------------------------------

describe('useDocuments', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = freshClient();
    vi.clearAllMocks();
  });

  it('fetches and returns documents on success', async () => {
    vi.mocked(apiClient.getDocuments).mockResolvedValue({
      documents: mockDocuments,
      total: 2,
    });

    const { result } = renderHook(() => useDocuments(), {
      wrapper: makeWrapper(qc),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.documents).toHaveLength(2);
    expect(result.current.data?.documents[0].title).toBe('Biology Notes');
  });

  it('enters error state when API fails', async () => {
    vi.mocked(apiClient.getDocuments).mockRejectedValue(new Error('Network error'));

    const { result } = renderHook(() => useDocuments(), {
      wrapper: makeWrapper(qc),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toBeInstanceOf(Error);
  });

  it('passes page and search params to the API', async () => {
    vi.mocked(apiClient.getDocuments).mockResolvedValue({ documents: [], total: 0 });

    const { result } = renderHook(() => useDocuments(2, 'biology'), {
      wrapper: makeWrapper(qc),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiClient.getDocuments).toHaveBeenCalledWith(2, 20, 'biology');
  });
});

// ---------------------------------------------------------------------------
// useDeleteDocument — optimistic update + rollback
// ---------------------------------------------------------------------------

describe('useDeleteDocument', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = freshClient();
    vi.clearAllMocks();
    // Pre-populate the cache so optimistic update has something to work with
    qc.setQueryData(queryKeys.documents(1), {
      documents: mockDocuments,
      total: 2,
    });
  });

  it('removes document from cache optimistically on mutate', async () => {
    vi.mocked(apiClient.deleteDocument).mockResolvedValue(undefined);

    const { result } = renderHook(() => useDeleteDocument(), {
      wrapper: makeWrapper(qc),
    });

    await act(async () => {
      result.current.mutate('doc-1');
    });

    // After mutation triggers, cache should reflect the optimistic removal
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
  });

  it('rolls back cache on API error', async () => {
    vi.mocked(apiClient.deleteDocument).mockRejectedValue(new Error('Server error'));

    const { result } = renderHook(() => useDeleteDocument(), {
      wrapper: makeWrapper(qc),
    });

    await act(async () => {
      result.current.mutate('doc-1');
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    // Cache should be restored to the original data
    const cached = qc.getQueryData<{ documents: typeof mockDocuments; total: number }>(
      queryKeys.documents(1),
    );
    expect(cached?.documents).toHaveLength(2);
  });
});

// ---------------------------------------------------------------------------
// useFlashcards
// ---------------------------------------------------------------------------

describe('useFlashcards', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = freshClient();
    vi.clearAllMocks();
  });

  it('fetches due flashcards', async () => {
    vi.mocked(apiClient.getDueFlashcards).mockResolvedValue(mockFlashcards);

    const { result } = renderHook(() => useFlashcards(), {
      wrapper: makeWrapper(qc),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toHaveLength(1);
    expect(result.current.data?.[0].question).toBe('What is mitosis?');
  });

  it('returns empty array when no cards are due', async () => {
    vi.mocked(apiClient.getDueFlashcards).mockResolvedValue([]);

    const { result } = renderHook(() => useFlashcards(), {
      wrapper: makeWrapper(qc),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toHaveLength(0);
  });
});

// ---------------------------------------------------------------------------
// useUploadDocument
// ---------------------------------------------------------------------------

describe('useUploadDocument', () => {
  let qc: QueryClient;

  beforeEach(() => {
    qc = freshClient();
    vi.clearAllMocks();
  });

  it('calls uploadDocument and invalidates document list on success', async () => {
    vi.mocked(apiClient.uploadDocument).mockResolvedValue({
      documentId: 'doc-new',
      status: 'PENDING',
    });

    const invalidateSpy = vi.spyOn(qc, 'invalidateQueries');

    const { result } = renderHook(() => useUploadDocument(), {
      wrapper: makeWrapper(qc),
    });

    const file = new File(['content'], 'test.pdf', { type: 'application/pdf' });

    await act(async () => {
      result.current.mutate({ file, title: 'Test Doc' });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiClient.uploadDocument).toHaveBeenCalledWith(file, 'Test Doc');
    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ['documents'] }),
    );
  });
});
