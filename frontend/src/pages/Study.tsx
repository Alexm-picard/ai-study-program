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

const MODE_SHORT: Record<TutoringMode, string> = {
  DIRECT_EXPLANATION: 'Direct',
  SOCRATIC_QUESTIONING: 'Socratic',
  ACTIVE_RECALL: 'Recall',
  FLASHCARD_GENERATION: 'Generate',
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
    <div className="flex items-center gap-1.5 px-4 py-3.5">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="w-2 h-2 bg-on-surface-variant/30 rounded-full animate-bounce"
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
    <div className="mt-3 pt-3 border-t border-outline-variant/30">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 text-xs text-on-surface-variant hover:text-on-surface transition-colors font-inter font-medium"
      >
        <span className="material-symbols-outlined text-[15px]">
          {open ? 'expand_less' : 'expand_more'}
        </span>
        {chunks.length} source{chunks.length !== 1 ? 's' : ''}
      </button>
      {open && (
        <div className="mt-2 space-y-2">
          {chunks.map((chunk, i) => (
            <div
              key={i}
              onClick={() => navigate(`/documents/${chunk.documentId}/view?chunkId=${chunk.chunkId}`)}
              className="border-l-2 border-primary/40 pl-3 cursor-pointer hover:bg-primary/5 rounded-r-lg transition-colors py-1"
              title="Click to view in document"
            >
              <p className="text-xs text-on-surface-variant line-clamp-3 font-inter leading-relaxed">{chunk.content}</p>
              <p className="text-xs text-primary/70 mt-0.5 font-inter">
                {Math.round(chunk.similarity * 100)}% match · view in document →
              </p>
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
    <div className="mt-3 pt-3 border-t border-outline-variant/30">
      <p className="text-[10px] font-bold uppercase tracking-widest text-on-surface-variant font-inter mb-2">Generated Flashcards</p>
      <div className="space-y-2">
        {flashcards.map((card, idx) => (
          <div key={idx} className="bg-surface-container-lowest border border-outline-variant/30 rounded-xl p-3 text-xs">
            <p className="font-semibold text-on-surface">Q: {card.question}</p>
            <p className="text-on-surface-variant mt-1 font-inter leading-relaxed">A: {card.answer}</p>
            <button
              onClick={() => save(card, idx)}
              disabled={saved.has(idx) || saving === idx}
              className={`mt-2 inline-flex items-center gap-1 text-xs font-bold transition-colors disabled:opacity-50 ${
                saved.has(idx) ? 'text-green-600' : 'text-primary hover:text-primary/80'
              }`}
            >
              <span className="material-symbols-outlined text-[13px]">
                {saved.has(idx) ? 'check_circle' : 'add_circle'}
              </span>
              {saved.has(idx) ? 'Saved' : saving === idx ? 'Saving…' : 'Save to deck'}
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
        <div className="max-w-[75%] bg-primary text-on-primary rounded-2xl rounded-tr-sm px-4 py-3 text-sm whitespace-pre-wrap font-inter leading-relaxed shadow-sm">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start mb-4">
      <div className="max-w-[82%] bg-surface-container-low rounded-2xl rounded-tl-sm px-4 py-3 text-sm shadow-sm border border-outline-variant/20">
        <p className="text-on-surface whitespace-pre-wrap font-inter leading-relaxed">{message.content}</p>

        {message.confidence !== undefined && message.confidence > 0 && (
          <p className="mt-2 text-xs text-on-surface-variant/60 font-inter">
            Confidence: {Math.round(message.confidence * 100)}%
          </p>
        )}

        {message.followUpQuestions && message.followUpQuestions.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {message.followUpQuestions.map((q, i) => (
              <button
                key={i}
                onClick={() => onFollowUp(q)}
                className="text-xs bg-surface-container-lowest border border-outline-variant/40 hover:border-primary/40 hover:text-primary rounded-full px-3 py-1 text-on-surface-variant transition-all font-inter"
              >
                {q}
              </button>
            ))}
          </div>
        )}

        {message.sourceChunks && message.sourceChunks.length > 0 && (
          <SourcesAccordion chunks={message.sourceChunks} />
        )}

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
      .catch(() => {});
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
      setSessions((prev) =>
        prev.map((s) =>
          s.sessionId === sessionId
            ? { ...s, lastMessageAt: new Date().toISOString(), messageCount: s.messageCount + 2 }
            : s
        )
      );
    } catch (err: any) {
      const detail = err.response?.data?.detail;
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
        <div className="fixed top-20 right-6 z-50 flex items-center gap-2 bg-inverse-surface text-inverse-on-surface text-sm px-4 py-3 rounded-xl shadow-2xl font-inter font-medium">
          <span className="material-symbols-outlined text-[16px]">check_circle</span>
          {toast}
        </div>
      )}

      <div className="flex h-[calc(100vh-6rem)] -mx-10 -mb-12 overflow-hidden">
        {/* Sidebar */}
        <div className="w-72 flex-shrink-0 bg-surface-container-low border-r border-outline-variant/30 flex flex-col">
          {/* New chat + mode selector */}
          <div className="p-4 border-b border-outline-variant/30 space-y-3">
            <button
              onClick={startNewSession}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 bg-primary hover:opacity-90 text-on-primary text-sm font-bold rounded-xl transition-all active:scale-[0.98]"
            >
              <span className="material-symbols-outlined text-[18px]">add</span>
              New Chat
            </button>

            {/* Mode pills — 2×2 grid */}
            <div className="grid grid-cols-2 gap-1 p-1 bg-surface-container-highest rounded-xl">
              {(Object.entries(MODE_SHORT) as [TutoringMode, string][]).map(([val, label]) => (
                <button
                  key={val}
                  onClick={() => setTutoringMode(val)}
                  className={`text-xs font-semibold py-1.5 px-2 rounded-lg transition-all text-center ${
                    tutoringMode === val
                      ? 'bg-white dark:bg-surface-container text-primary shadow-sm'
                      : 'text-on-surface-variant hover:text-on-surface'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* Session list */}
          <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
            {sessions.length === 0 && (
              <p className="text-xs text-on-surface-variant text-center mt-6 font-inter">No conversations yet</p>
            )}
            {sessions.map((session) => (
              <div
                key={session.sessionId}
                onClick={() => loadSession(session.sessionId)}
                className={`group flex items-start justify-between p-3 rounded-xl cursor-pointer transition-all ${
                  currentSessionId === session.sessionId
                    ? 'bg-primary/10 text-primary'
                    : 'hover:bg-surface-container text-on-surface'
                }`}
              >
                <div className="flex-1 min-w-0 mr-2">
                  <p className="text-sm font-semibold truncate">{session.title}</p>
                  <p className="text-xs text-on-surface-variant mt-0.5 font-inter">
                    {session.lastMessageAt
                      ? formatDate(session.lastMessageAt)
                      : formatDate(session.createdAt)}
                  </p>
                </div>
                <button
                  onClick={(e) => deleteSession(session.sessionId, e)}
                  className="opacity-0 group-hover:opacity-100 text-on-surface-variant hover:text-error transition-all p-1 rounded-lg hover:bg-error/10 flex-shrink-0"
                  title="Delete conversation"
                >
                  <span className="material-symbols-outlined text-[16px]">close</span>
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* Main chat area */}
        <div className="flex-1 flex flex-col min-w-0 bg-surface">
          {/* Messages */}
          <div className="flex-1 min-h-0 overflow-y-auto px-6 py-6">
            {!currentSessionId && !loadingSession && (
              <div className="h-full flex flex-col items-center justify-center text-center">
                <div className="w-16 h-16 rounded-2xl bg-primary/10 flex items-center justify-center mb-4">
                  <span className="material-symbols-outlined text-primary text-3xl">chat</span>
                </div>
                <p className="text-lg font-bold text-on-surface">Start a conversation</p>
                <p className="text-sm text-on-surface-variant font-inter mt-1">Ask anything about your study materials</p>
                <button
                  onClick={startNewSession}
                  className="mt-5 py-2.5 px-6 bg-primary hover:opacity-90 text-on-primary text-sm font-bold rounded-xl transition-all active:scale-[0.98]"
                >
                  New Chat
                </button>
              </div>
            )}

            {loadingSession && (
              <div className="h-full flex items-center justify-center">
                <span className="material-symbols-outlined text-on-surface-variant text-3xl animate-spin">progress_activity</span>
              </div>
            )}

            {!loadingSession && currentSessionId && messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center">
                <span className="material-symbols-outlined text-4xl text-outline mb-2">chat_bubble_outline</span>
                <p className="text-sm text-on-surface-variant font-inter">Send a message to start chatting</p>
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
                <div className="bg-surface-container-low rounded-2xl rounded-tl-sm shadow-sm border border-outline-variant/20">
                  <TypingIndicator />
                </div>
              </div>
            )}

            {error && (
              <div className="mb-4 flex items-center gap-2 rounded-xl bg-error-container/30 border border-error/20 px-4 py-3">
                <span className="material-symbols-outlined text-error text-[18px]">error</span>
                <p className="text-sm text-on-error-container font-inter">{error}</p>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input bar */}
          <div className="flex-shrink-0 border-t border-outline-variant/30 p-4 bg-surface">
            <div className="max-w-4xl mx-auto">
              <div className="flex items-end gap-3 bg-surface-container-low border border-outline-variant/30 rounded-2xl p-3 focus-within:border-primary/40 focus-within:ring-1 focus-within:ring-primary/10 transition-all">
                <textarea
                  id="chat-message"
                  name="chat-message"
                  ref={textareaRef}
                  value={input}
                  onChange={handleTextareaChange}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask about your study materials… (Enter to send, Shift+Enter for newline)"
                  disabled={loading}
                  rows={2}
                  maxLength={1000}
                  className="flex-1 resize-none bg-transparent text-sm text-on-surface placeholder:text-on-surface-variant/50 focus:outline-none disabled:opacity-50 font-inter leading-relaxed"
                  style={{ minHeight: '48px', maxHeight: '144px' }}
                />
                <div className="flex items-center gap-2 flex-shrink-0">
                  <span className={`text-xs pointer-events-none font-inter ${input.length >= 950 ? 'text-error' : 'text-on-surface-variant/50'}`}>
                    {input.length}/1000
                  </span>
                  <button
                    onClick={sendMessage}
                    disabled={loading || !input.trim()}
                    className="p-2.5 bg-primary hover:opacity-90 text-on-primary rounded-xl disabled:opacity-40 transition-all active:scale-[0.97]"
                    title="Send message"
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                      <path d="M3.478 2.405a.75.75 0 00-.926.94l2.432 7.905H13.5a.75.75 0 010 1.5H4.984l-2.432 7.905a.75.75 0 00.926.94 60.519 60.519 0 0018.445-8.986.75.75 0 000-1.218A60.517 60.517 0 003.478 2.405z" />
                    </svg>
                  </button>
                </div>
              </div>
              <p className="text-center text-xs text-on-surface-variant/50 mt-2 font-inter">
                Powered by your study materials · {TUTORING_MODE_LABELS[tutoringMode]} mode
              </p>
            </div>
          </div>
        </div>
      </div>
    </Layout>
  );
};
