import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { Documents } from '../pages/Documents';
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
  return render(
    <BrowserRouter>
      <AuthProvider>
        <Documents />
      </AuthProvider>
    </BrowserRouter>
  );
};

describe('Documents', () => {
  beforeEach(() => {
    vi.mocked(api.getCurrentUser).mockResolvedValue(mockUser);
    vi.mocked(api.getDocuments).mockResolvedValue({
      documents: mockDocuments,
      total: 1,
    });
  });

  it('renders documents page', async () => {
    renderDocuments();

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Documents' })).toBeInTheDocument();
    });
  });

  it('displays upload area', async () => {
    renderDocuments();

    await waitFor(() => {
      expect(screen.getByText(/Upload a file/i)).toBeInTheDocument();
      expect(screen.getByText(/PDF, PNG, JPG, MP3, WAV, TXT, DOCX/i)).toBeInTheDocument();
    });
  });

  it('displays document list', async () => {
    renderDocuments();

    await waitFor(() => {
      expect(screen.getByText('Test Document')).toBeInTheDocument();
      expect(screen.getByText('PDF')).toBeInTheDocument();
      expect(screen.getByText('COMPLETED')).toBeInTheDocument();
    });
  });

  it('shows empty state when no documents', async () => {
    vi.mocked(api.getDocuments).mockResolvedValue({
      documents: [],
      total: 0,
    });

    renderDocuments();

    await waitFor(() => {
      expect(screen.getByText(/No documents yet/i)).toBeInTheDocument();
    });
  });
});
