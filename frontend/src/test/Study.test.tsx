import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { BrowserRouter } from 'react-router-dom';
import { Study } from '../pages/Study';
import { AuthProvider } from '../contexts/AuthContext';
import { api } from '../lib/api';

vi.mock('../lib/api', () => ({
  api: {
    setTokenGetter: vi.fn(),
    listChatSessions: vi.fn().mockResolvedValue([]),
    createChatSession: vi
      .fn()
      .mockResolvedValue({ sessionId: 'session1', title: 'Test', messages: [] }),
    getChatSession: vi
      .fn()
      .mockResolvedValue({ sessionId: 'session1', title: 'Test', messages: [] }),
    deleteChatSession: vi.fn().mockResolvedValue(undefined),
    sendChatMessage: vi.fn().mockResolvedValue({
      messageId: 'msg1',
      role: 'assistant',
      content: 'This is a test answer',
      createdAt: '',
    }),
    query: vi.fn(),
    listDocuments: vi.fn().mockResolvedValue({ documents: [], total: 0 }),
    getGapReport: vi.fn().mockResolvedValue({ gaps: [] }),
    getDifficultyLevel: vi.fn().mockResolvedValue({ level: 'medium' }),
  },
}));

const renderStudy = () => {
  return render(
    <BrowserRouter>
      <AuthProvider>
        <Study />
      </AuthProvider>
    </BrowserRouter>,
  );
};

describe('Study', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.listChatSessions).mockResolvedValue([]);
  });

  it('renders the chat input area', async () => {
    renderStudy();
    await waitFor(() => {
      expect(screen.getByRole('textbox')).toBeInTheDocument();
    });
  });

  it('renders new chat button', async () => {
    renderStudy();
    await waitFor(() => {
      const newChatButtons = screen.getAllByText('New Chat');
      expect(newChatButtons.length).toBeGreaterThan(0);
    });
  });

  it('chat textarea accepts input', async () => {
    renderStudy();
    await waitFor(() => expect(screen.getByRole('textbox')).toBeInTheDocument());

    const textarea = screen.getByRole('textbox') as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'What is machine learning?' } });

    expect(textarea.value).toBe('What is machine learning?');
  });

  it('send button is disabled when input is empty', async () => {
    renderStudy();
    await waitFor(() => expect(screen.getByRole('textbox')).toBeInTheDocument());

    const sendButton = screen.getByRole('button', { name: 'Send message' });
    expect(sendButton).toBeDisabled();
  });

  it('send button is enabled when input has text', async () => {
    renderStudy();
    await waitFor(() => expect(screen.getByRole('textbox')).toBeInTheDocument());

    const textarea = screen.getByRole('textbox');
    fireEvent.change(textarea, { target: { value: 'Test question' } });

    expect(screen.getByRole('button', { name: 'Send message' })).not.toBeDisabled();
  });

  it('shows "No conversations yet" when session list is empty', async () => {
    renderStudy();
    await waitFor(() => {
      expect(screen.getByText('No conversations yet')).toBeInTheDocument();
    });
  });

  it('displays chat response after sending a message', async () => {
    vi.mocked(api.createChatSession).mockResolvedValue({
      sessionId: 'session1',
      title: 'Test',
      messages: [],
    });
    vi.mocked(api.sendChatMessage).mockResolvedValue({
      messageId: 'msg1',
      role: 'assistant',
      content: 'This is a test answer',
      createdAt: new Date().toISOString(),
      followUpQuestions: [],
      generatedFlashcards: [],
      confidence: 0.9,
      sourceChunks: [],
    });

    renderStudy();
    await waitFor(() => expect(screen.getByRole('textbox')).toBeInTheDocument());

    // Start a new session first
    const newChatButton = screen.getAllByText('New Chat')[0];
    fireEvent.click(newChatButton);

    await waitFor(() => expect(api.createChatSession).toHaveBeenCalled());

    const textarea = screen.getByRole('textbox');
    fireEvent.change(textarea, { target: { value: 'Test question' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }));

    await waitFor(() => {
      expect(screen.getByText('This is a test answer')).toBeInTheDocument();
    });
  });

  it('shows session list populated after loading', async () => {
    vi.mocked(api.listChatSessions).mockResolvedValue([
      {
        sessionId: 'ses1',
        title: 'Past session',
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      },
    ]);

    renderStudy();

    await waitFor(() => {
      expect(screen.getByText('Past session')).toBeInTheDocument();
    });
  });
});
