import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Documents } from '../pages/Documents';
import { AuthProvider } from '../contexts/AuthContext';
import { api } from '../lib/api';

vi.mock('../lib/api', () => ({
  api: {
    setTokenGetter: vi.fn(),
    getDocuments: vi.fn(),
    checkDriveConnected: vi.fn(),
    deleteDocument: vi.fn(),
    reprocessDocument: vi.fn(),
    uploadDocument: vi.fn(),
  },
}));

const mockDocuments = [
  {
    documentId: 'doc1',
    userId: '123',
    title: 'Test Document',
    fileType: 'PDF' as const,
    fileSize: 1000000,
    processingStatus: 'COMPLETED' as const,
    createdAt: '2024-01-01',
  },
];

const renderDocuments = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Documents />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>,
  );
};

describe('Documents', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getDocuments).mockResolvedValue({ documents: mockDocuments, total: 1 });
    vi.mocked(api.checkDriveConnected).mockResolvedValue({ connected: false });
  });

  it('renders Library heading', async () => {
    renderDocuments();
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Library' })).toBeInTheDocument();
    });
  });

  it('displays upload area', async () => {
    renderDocuments();
    await waitFor(() => {
      expect(screen.getByText('Upload a file')).toBeInTheDocument();
    });
  });

  it('displays document title after loading', async () => {
    renderDocuments();
    await waitFor(() => {
      expect(screen.getByText('Test Document')).toBeInTheDocument();
    });
  });

  it('shows empty state when no documents', async () => {
    vi.mocked(api.getDocuments).mockResolvedValue({ documents: [], total: 0 });
    renderDocuments();
    await waitFor(() => {
      expect(screen.getByText('No files yet')).toBeInTheDocument();
    });
  });
});
