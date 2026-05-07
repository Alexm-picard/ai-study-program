/**
 * React Query hooks for StudyForesight API calls.
 *
 * Each hook wraps an ApiClient method with React Query caching, background
 * refetching, and optimistic updates where appropriate.  Import these hooks
 * in page components instead of calling the API client directly.
 */

import {
  useQuery,
  useMutation,
  useQueryClient,
  type UseQueryResult,
  type UseMutationResult,
} from '@tanstack/react-query';
import { api as apiClient } from '../lib/api';
import type {
  Document,
  Flashcard,
  ReviewRequest,
  ReviewResponse,
  ChatSession,
  ChatSessionDetail,
} from '../types';

// ---------------------------------------------------------------------------
// Query keys
// ---------------------------------------------------------------------------

export const queryKeys = {
  documents: (page?: number, search?: string) => ['documents', { page, search }] as const,
  document: (id: string) => ['documents', id] as const,
  documentPreview: (id: string) => ['documents', id, 'preview'] as const,
  flashcards: () => ['flashcards', 'due'] as const,
  chatSessions: () => ['chatSessions'] as const,
  chatSession: (id: string) => ['chatSessions', id] as const,
};

// ---------------------------------------------------------------------------
// Document hooks
// ---------------------------------------------------------------------------

export function useDocuments(
  page = 1,
  search?: string,
): UseQueryResult<{ documents: Document[]; total: number }> {
  return useQuery({
    queryKey: queryKeys.documents(page, search),
    queryFn: () => apiClient.getDocuments(page, 20, search),
    staleTime: 30_000,
  });
}

export function useDocument(id: string): UseQueryResult<Document> {
  return useQuery({
    queryKey: queryKeys.document(id),
    queryFn: () => apiClient.getDocumentStatus(id),
    enabled: Boolean(id),
  });
}

export function useUploadDocument(): UseMutationResult<
  { documentId: string; status: string },
  Error,
  { file: File; title: string }
> {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ file, title }) => apiClient.uploadDocument(file, title),
    onSuccess: () => {
      // Invalidate all document list queries so the new document appears
      qc.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

export function useDeleteDocument(): UseMutationResult<
  void,
  Error,
  string,
  { previousDocs: { documents: Document[]; total: number } | undefined }
> {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) => apiClient.deleteDocument(documentId),

    // Optimistic update: remove the document from cache immediately
    onMutate: async (documentId) => {
      await qc.cancelQueries({ queryKey: ['documents'] });
      const previousDocs = qc.getQueryData<{ documents: Document[]; total: number }>(
        queryKeys.documents(1),
      );
      qc.setQueryData(
        queryKeys.documents(1),
        (old: { documents: Document[]; total: number } | undefined) => {
          if (!old) return old;
          return {
            ...old,
            documents: old.documents.filter((d) => d.documentId !== documentId),
            total: old.total - 1,
          };
        },
      );
      return { previousDocs };
    },

    // Roll back if the delete fails
    onError: (_err, _id, context) => {
      if (context?.previousDocs) {
        qc.setQueryData(queryKeys.documents(1), context.previousDocs);
      }
    },

    onSettled: () => {
      qc.invalidateQueries({ queryKey: ['documents'] });
    },
  });
}

// ---------------------------------------------------------------------------
// Flashcard hooks
// ---------------------------------------------------------------------------

export function useFlashcards(limit = 20): UseQueryResult<Flashcard[]> {
  return useQuery({
    queryKey: queryKeys.flashcards(),
    queryFn: () => apiClient.getDueFlashcards(limit),
    // Refresh every 2 minutes in the background so newly-due cards appear
    refetchInterval: 120_000,
    staleTime: 60_000,
  });
}

export function useReviewFlashcard(): UseMutationResult<
  ReviewResponse,
  Error,
  { cardId: string; data: ReviewRequest }
> {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ cardId, data }) => apiClient.reviewFlashcard(cardId, data),
    onSuccess: () => {
      // After a review the due-card list changes — invalidate to get fresh data
      qc.invalidateQueries({ queryKey: queryKeys.flashcards() });
    },
  });
}

// ---------------------------------------------------------------------------
// Chat session hooks
// ---------------------------------------------------------------------------

export function useChatSessions(): UseQueryResult<ChatSession[]> {
  return useQuery({
    queryKey: queryKeys.chatSessions(),
    queryFn: () => apiClient.listChatSessions(),
    staleTime: 60_000,
  });
}

export function useChatSession(sessionId: string): UseQueryResult<ChatSessionDetail> {
  return useQuery({
    queryKey: queryKeys.chatSession(sessionId),
    queryFn: () => apiClient.getChatSession(sessionId),
    enabled: Boolean(sessionId),
    staleTime: 5_000,
  });
}
