import { useState, useEffect, useRef, useCallback } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import type { ChatSession, ChatMessage, GeneratedFlashcard } from '../types';
import { Layout } from '../components/Layout';

type TutoringMode = 'SOCRATIC_QUESTIONING' | 'DIRECT_EXPLANATION' | 'ACTIVE_RECALL' | 'FLASHCARD_GENERATION';

const TUTORING_MODE_LABELS: Record<TutoringMode, string> = {
  DIRECT_EXPLANATION: 'Direct Explanation',
  SOCRATIC_QUESTIONING: 'Socratic Questioning',
  ACTIVE_RECALL: 'Active Recall',
  FLASHCARD_GENERATION: 'Flashcard Generation',
};

const MODE_PARAM_MAP: Record<string, TutoringMode> = {
  socratic: 'SOCRATIC_QUESTIONING',
  direct: 'DIRECT_EXPLANATION',
  recall: 'ACTIVE_RECALL',
  generate: 'FLASHCARD_GENERATION',
};

// ---- Sub-components ----

function TypingIndicator() {
  return (
    <div className="flex items-center gap-1 px-4 py-3">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
          style={{ animationDelay: `${i * 0.15}s` }}
        />
      ))}
    </div>
  );
}

function SourcesAccordion({ chunks }: { chunks: NonNullable<ChatMessage['sourceChunks']> }) {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();

  if (!chunks.length) return null;
  return (
    <div className="mt-3 border-t border-gray-200 pt-2">
      <button
        onClick={() => setOpen(!open)}
        className="text-xs text-gray-500 hover:text-gray-700 flex items-center gap-1"
      >
        <span>{open ? '▾' : '▸'}</span>
        {chunks.length} source{chunks.length !== 1 ? 's' : ''}
      </button>
      {open && (
        <div className="mt-2 space-y-2">
          {chunks.map((chunk, i) => (
            <div
              key={i}
              onClick={() => navigate(`/documents/${chunk.documentId}/view?chunkId=${chunk.chunkId}`)}
              className="border-l-2 border-blue-400 pl-2 cursor-pointer hover:bg-blue-50 rounded-r transition-colors"
              title="Click to view in document"
            >
              <p className="text-xs text-gray-600 line-clamp-3">{chunk.content}</p>
              <p className="text-xs text-blue-400 mt-0.5">{Math.round(chunk.similarity * 100)}% match · view in document →</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function FlashcardsSaver({
  flashcards,
  onSaved,
}: {
  flashcards: GeneratedFlashcard[];
  onSaved: (msg: string) => void;
}) {
  const [saved, setSaved] = useState<Set<number>>(new Set());
  const [saving, setSaving] = useState<number | null>(null);

  const save = async (card: GeneratedFlashcard, idx: number) => {
    if (saved.has(idx) || saving !== null) return;
    setSaving(idx);
    try {
      await api.createFlashcard(card.question, card.answer);
      setSaved((prev) => new Set([...prev, idx]));
      onSaved('Flashcard saved!');
    } catch {
      onSaved('Failed to save flashcard');
    } finally {
      setSaving(null);
    }
  };

  if (!flashcards.length) return null;
  return (
    <div className="mt-3 border-t border-gray-200 pt-2">
      <p className="text-xs text-gray-500 mb-2">Generated flashcards</p>
      <div className="space-y-2">
        {flashcards.map((card, idx) => (
          <div key={idx} className="bg-white border border-gray-200 rounded p-2 text-xs">
            <p className="font-medium text-gray-800">Q: {card.question}</p>
            <p className="text-gray-600 mt-1">A: {card.answer}</p>
            <button
              onClick={() => save(card, idx)}
              disabled={saved.has(idx) || saving === idx}
              className="mt-1 text-xs text-blue-600 hover:text-blue-800 disabled:text-gray-400"
            >
              {saved.has(idx) ? '✓ Saved' : saving === idx ? 'Saving…' : 'Save to deck'}
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function MessageBubble({
  message,
  onFollowUp,
  onFlashcardSaved,
}: {
  message: ChatMessage;
  onFollowUp: (q: string) => void;
  onFlashcardSaved: (msg: string) => void;
}) {
  const isUser = message.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end mb-4">
        <div className="max-w-[75%] bg-blue-600 text-white rounded-2xl rounded-tr-sm px-4 py-2.5 text-sm whitespace-pre-wrap">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start mb-4">
      <div className="max-w-[80%] bg-gray-100 rounded-2xl rounded-tl-sm px-4 py-3 text-sm">
        <p className="text-gray-800 whitespace-pre-wrap">{message.content}</p>

        {/* Confidence */}
        {message.confidence !== undefined && message.confidence > 0 && (
          <p className="mt-2 text-xs text-gray-400">
            Confidence: {Math.round(message.confidence * 100)}%
          </p>
        )}

        {/* Follow-up questions */}
        {message.followUpQuestions && message.followUpQuestions.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {message.followUpQuestions.map((q, i) => (
              <button
                key={i}
                onClick={() => onFollowUp(q)}
                className="text-xs bg-white border border-gray-300 hover:border-blue-400 hover:text-blue-600 rounded-full px-3 py-1 text-gray-600 transition-colors"
              >
                {q}
              </button>
            ))}
          </div>
        )}

        {/* Sources */}
        {message.sourceChunks && message.sourceChunks.length > 0 && (
          <SourcesAccordion chunks={message.sourceChunks} />
        )}

        {/* Flashcards */}
        {message.generatedFlashcards && message.generatedFlashcards.length > 0 && (
          <FlashcardsSaver flashcards={message.generatedFlashcards} onSaved={onFlashcardSaved} />
        )}
      </div>
    </div>
  );
}

// ---- Main component ----

export const Study = () => {
  const [searchParams] = useSearchParams();
  const initialMode: TutoringMode =
    MODE_PARAM_MAP[searchParams.get('mode')?.toLowerCase() ?? ''] ?? 'DIRECT_EXPLANATION';

  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [tutoringMode, setTutoringMode] = useState<TutoringMode>(initialMode);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [loadingSession, setLoadingSession] = useState(false);
  const [toast, setToast] = useState('');
  const [error, setError] = useState('');

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading, scrollToBottom]);

  const loadSession = useCallback(async (sessionId: string) => {
    setLoadingSession(true);
    setError('');
    try {
      const detail = await api.getChatSession(sessionId);
      setCurrentSessionId(sessionId);
      setMessages(detail.messages);
      // Sync tutoring mode from session (backend stores lowercase, frontend uses uppercase)
      const upperMode = detail.tutoringMode?.toUpperCase() as TutoringMode;
      if (upperMode && upperMode in TUTORING_MODE_LABELS) {
        setTutoringMode(upperMode);
      }
    } catch {
      setError('Failed to load session');
    } finally {
      setLoadingSession(false);
    }
  }, []);

  // Load session list on mount — prefer ?session= param, else most recent
  const sessionParam = searchParams.get('session');
  useEffect(() => {
    api.listChatSessions()
      .then((data: ChatSession[]) => {
        setSessions(data);
        if (sessionParam && data.some((s: ChatSession) => s.sessionId === sessionParam)) {
          loadSession(sessionParam);
        } else if (data.length > 0) {
          loadSession(data[0].sessionId);
        }
      })
      .catch(() => {/* fail silently */});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadSession]);

  const startNewSession = async () => {
    setError('');
    try {
      const session = await api.createChatSession({ tutoringMode });
      setSessions((prev) => [session, ...prev]);
      setCurrentSessionId(session.sessionId);
      setMessages([]);
    } catch {
      setError('Failed to create session');
    }
  };

  const deleteSession = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Delete this conversation?')) return;
    try {
      await api.deleteChatSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.sessionId !== sessionId));
      if (currentSessionId === sessionId) {
        setCurrentSessionId(null);
        setMessages([]);
      }
    } catch {
      setError('Failed to delete session');
    }
  };

  const sendMessage = async () => {
    const content = input.trim();
    if (!content || loading) return;

    // Ensure we have a session
    let sessionId = currentSessionId;
    if (!sessionId) {
      try {
        const session = await api.createChatSession({ tutoringMode });
        setSessions((prev) => [session, ...prev]);
        setCurrentSessionId(session.sessionId);
        sessionId = session.sessionId;
      } catch {
        setError('Failed to create session');
        return;
      }
    }

    const userMsg: ChatMessage = {
      messageId: `temp-user-${Date.now()}`,
      role: 'user',
      content,
      createdAt: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setLoading(true);
    setError('');

    try {
      const assistantMsg = await api.sendChatMessage(sessionId, content);
      setMessages((prev) => [...prev, assistantMsg]);
      // Update session list title/timestamp
      setSessions((prev) =>
        prev.map((s) =>
          s.sessionId === sessionId
            ? { ...s, lastMessageAt: new Date().toISOString(), messageCount: s.messageCount + 2 }
            : s
        )
      );
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      // Pydantic v2 returns detail as an array of {type, loc, msg, input, ctx} objects
      const errorMsg = Array.isArray(detail)
        ? detail.map((e: any) => e.msg ?? String(e)).join('; ')
        : (typeof detail === 'string' ? detail : 'Failed to send message');
      console.error('Send message error:', detail);
      setError(errorMsg);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const handleTextareaChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value);
  };

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3000);
  };

  const formatDate = (iso: string) => {
    const d = new Date(iso);
    const now = new Date();
    const diff = now.getTime() - d.getTime();
    if (diff < 60_000) return 'just now';
    if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`;
    if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)}h ago`;
    return d.toLocaleDateString();
  };

  return (
    <Layout>
      {/* Toast */}
      {toast && (
        <div className="fixed top-4 right-4 z-50 bg-gray-800 text-white text-sm px-4 py-2 rounded-lg shadow-lg">
          {toast}
        </div>
      )}

      <div className="flex h-[calc(100vh-6rem)] -mx-10 -mb-12 overflow-hidden">
        {/* Sidebar */}
        <div className="w-72 flex-shrink-0 bg-gray-50 border-r border-gray-200 flex flex-col">
          {/* New chat + mode */}
          <div className="p-3 border-b border-gray-200 space-y-2">
            <button
              onClick={startNewSession}
              className="w-full flex items-center justify-center gap-2 py-2 px-3 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-lg transition-colors"
            >
              <span className="text-lg leading-none">+</span> New Chat
            </button>
            <select
              id="tutoring-mode"
              name="tutoring-mode"
              value={tutoringMode}
              onChange={(e) => setTutoringMode(e.target.value as TutoringMode)}
              className="w-full text-sm px-2 py-1.5 border border-gray-300 rounded-md bg-white focus:outline-none focus:ring-1 focus:ring-blue-500"
            >
              {(Object.entries(TUTORING_MODE_LABELS) as [TutoringMode, string][]).map(([val, label]) => (
                <option key={val} value={val}>{label}</option>
              ))}
            </select>
          </div>

          {/* Session list */}
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {sessions.length === 0 && (
              <p className="text-xs text-gray-400 text-center mt-4">No conversations yet</p>
            )}
            {sessions.map((session) => (
              <div
                key={session.sessionId}
                onClick={() => loadSession(session.sessionId)}
                className={`group flex items-start justify-between p-2.5 rounded-lg cursor-pointer transition-colors ${
                  currentSessionId === session.sessionId
                    ? 'bg-blue-100 text-blue-900'
                    : 'hover:bg-gray-100 text-gray-700'
                }`}
              >
                <div className="flex-1 min-w-0 mr-1">
                  <p className="text-sm font-medium truncate">{session.title}</p>
                  <p className="text-xs text-gray-400 mt-0.5">
                    {session.lastMessageAt
                      ? formatDate(session.lastMessageAt)
                      : formatDate(session.createdAt)}
                  </p>
                </div>
                <button
                  onClick={(e) => deleteSession(session.sessionId, e)}
                  className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-red-500 text-xs p-0.5 transition-opacity flex-shrink-0"
                  title="Delete conversation"
                >
                  ✕
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* Main chat area */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* Messages — min-h-0 is required for overflow-y-auto to work inside a flex column */}
          <div className="flex-1 min-h-0 overflow-y-auto px-4 py-4">
            {!currentSessionId && !loadingSession && (
              <div className="h-full flex flex-col items-center justify-center text-center text-gray-400">
                <div className="text-5xl mb-4">💬</div>
                <p className="text-lg font-medium text-gray-600">Start a conversation</p>
                <p className="text-sm mt-1">Ask anything about your study materials</p>
                <button
                  onClick={startNewSession}
                  className="mt-4 py-2 px-4 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-lg"
                >
                  New Chat
                </button>
              </div>
            )}

            {loadingSession && (
              <div className="h-full flex items-center justify-center">
                <div className="text-gray-400 text-sm">Loading…</div>
              </div>
            )}

            {!loadingSession && currentSessionId && messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center text-gray-400">
                <p className="text-sm">Send a message to start chatting</p>
              </div>
            )}

            {!loadingSession && messages.map((msg) => (
              <MessageBubble
                key={msg.messageId}
                message={msg}
                onFollowUp={(q) => setInput(q)}
                onFlashcardSaved={showToast}
              />
            ))}

            {loading && (
              <div className="flex justify-start mb-4">
                <div className="bg-gray-100 rounded-2xl rounded-tl-sm">
                  <TypingIndicator />
                </div>
              </div>
            )}

            {error && (
              <div className="mb-4 rounded-md bg-red-50 p-3">
                <p className="text-sm text-red-700">{error}</p>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input bar — flex-shrink-0 keeps it pinned at the bottom */}
          <div className="flex-shrink-0 border-t border-gray-200 p-3 bg-white">
            <div className="flex items-end gap-2 max-w-4xl mx-auto">
              <div className="relative flex-1">
                <textarea
                  id="chat-message"
                  name="chat-message"
                  ref={textareaRef}
                  value={input}
                  onChange={handleTextareaChange}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask about your study materials… (Enter to send, Shift+Enter for newline)"
                  disabled={loading}
                  rows={3}
                  maxLength={1000}
                  className="w-full resize-none overflow-y-auto px-3 py-2 pb-5 border border-gray-300 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:opacity-50"
                  style={{ minHeight: '72px', maxHeight: '180px' }}
                />
                <span className={`absolute bottom-1.5 right-2.5 text-xs pointer-events-none ${input.length >= 950 ? 'text-red-400' : 'text-gray-400'}`}>
                  {input.length}/1000
                </span>
              </div>
              <button
                onClick={sendMessage}
                disabled={loading || !input.trim()}
                className="flex-shrink-0 p-2 bg-blue-600 hover:bg-blue-700 text-white rounded-xl disabled:opacity-40 transition-colors"
                title="Send message"
              >
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" className="w-5 h-5">
                  <path d="M3.478 2.405a.75.75 0 00-.926.94l2.432 7.905H13.5a.75.75 0 010 1.5H4.984l-2.432 7.905a.75.75 0 00.926.94 60.519 60.519 0 0018.445-8.986.75.75 0 000-1.218A60.517 60.517 0 003.478 2.405z" />
                </svg>
              </button>
            </div>
            <p className="text-center text-xs text-gray-400 mt-1.5">
              Powered by your study materials · {TUTORING_MODE_LABELS[tutoringMode]} mode
            </p>
          </div>
        </div>
      </div>
    </Layout>
  );
};
