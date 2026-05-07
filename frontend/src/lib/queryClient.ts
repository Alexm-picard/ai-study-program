import { QueryClient } from '@tanstack/react-query';

/**
 * Shared QueryClient instance.
 *
 * Defaults:
 *  - staleTime: 30s   — data stays fresh for 30 seconds before a background refetch
 *  - gcTime:    5min  — unused cache entries are garbage-collected after 5 minutes
 *  - retry:     2     — failed queries are retried up to 2 times before throwing
 *  - refetchOnWindowFocus: true — data refreshes when the user returns to the tab
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 300_000,
      retry: 2,
      refetchOnWindowFocus: true,
    },
    mutations: {
      retry: 0,
    },
  },
});
