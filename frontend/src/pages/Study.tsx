import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../lib/api';
import { querySchema } from '../lib/validation';
import type { ChatSession, ChatMessage, GapReport, DifficultyLevel } from '../types';
import { Layout } from '../components/Layout';
import type { TutoringMode } from '../features/study/index';
import {
  TUTORING_MODE_LABELS,
  MODE_SHORT,
  MODE_ICONS,
  MODE_PARAM_MAP,
  TypingIndicator,
  MessageBubble,
  InsightsPanel,
} from '../features/study/index';

// Only render the tail of long chat sessions by default. Each MessageBubble
// is non-trivial (renders citations + follow-ups + flashcard CTA), so
// rendering a 500-message history blocks the main thread on scroll.
// The "Show earlier messages" CTA reveals the full history when the user
// actually wants to scroll back.
const INITIAL_RENDER_TAIL = 100;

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
  const [gapReport, setGapReport] = useState<GapReport | null>(null);
  const [difficulty, setDifficulty] = useState<DifficultyLevel | null>(null);
  const [showInsights, setShowInsights] = useState(false);
  const [showEarlier, setShowEarlier] = useState(false);

  // When the session changes, re-tail the transcript so the user lands on
  // the newest messages rather than whatever they'd expanded last session.
  useEffect(() => {
    setShowEarlier(false);
  }, [currentSessionId]);

  const visibleMessages = useMemo(() => {
    if (showEarlier) return messages;
    if (messages.length <= INITIAL_RENDER_TAIL) return messages;
    return messages.slice(-INITIAL_RENDER_TAIL);
  }, [messages, showEarlier]);
  const hiddenEarlierCount = messages.length - visibleMessages.length;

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
  // Keep `sessionParam` out of deps intentionally: this effect hydrates the
  // initial session list once per `loadSession` identity change. Reacting
  // to URL `?session=` mutations is handled by the separate effect below,
  // which calls `loadSession` without re-fetching the session list.
  const initialHydrateRef = useRef(false);
  useEffect(() => {
    if (initialHydrateRef.current) return;
    initialHydrateRef.current = true;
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
  }, [loadSession, sessionParam]);

  useEffect(() => {
    api.getGapReport().then(setGapReport).catch(() => {});
    api.getDifficultyLevel().then(setDifficulty).catch(() => {});
  }, []);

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
    if (loading) return;
    const result = querySchema.safeParse({ question: input });
    if (!result.success) return;
    const content = result.data.question.trim();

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
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string | { msg?: string }[] } } };
      const detail = e.response?.data?.detail;
      const errorMsg = Array.isArray(detail)
        ? detail.map((d) => (typeof d === 'object' && d !== null ? (d as { msg?: string }).msg ?? String(d) : String(d))).join('; ')
        : (typeof detail === 'string' ? detail : 'Failed to send message');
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
      {toast && (
        <div className="fixed top-20 right-6 z-50 toast">
          <span className="material-symbols-outlined text-[16px]" style={{ fontVariationSettings: "'FILL' 1" }}>
            check_circle
          </span>
          {toast}
        </div>
      )}

      <div className="flex items-center justify-end mb-2 -mt-2">
        <button
          onClick={() => setShowInsights(v => !v)}
          className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors"
          style={{ backgroundColor: showInsights ? 'rgba(26,58,92,0.1)' : 'transparent', color: '#1a3a5c', fontFamily: "'Patrick Hand', cursive" }}
        >
          <span className="material-symbols-outlined text-[15px]">insights</span>
          {showInsights ? 'Hide insights' : 'Show insights'}
        </button>
      </div>

      <div className="flex h-[calc(100vh-7.5rem)] -mx-5 lg:-mx-8 -mb-12 overflow-hidden">

        {/* Sidebar */}
        <div className="w-64 flex-shrink-0 flex-col hidden md:flex" style={{ backgroundColor: '#f5f3e8', borderRight: '1px solid #d4cdb8' }}>
          <div className="p-4 space-y-3" style={{ borderBottom: '1px solid #d4cdb8' }}>
            <button
              onClick={startNewSession}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 hover:opacity-90 text-sm font-semibold rounded-lg transition-all active:scale-[0.98] sticky-wiggle"
              style={{ backgroundColor: '#fef08a', color: '#1c1410', boxShadow: '2px 3px 0 rgba(0,0,0,0.15)', fontFamily: "'Patrick Hand', cursive" }}
            >
              <span className="material-symbols-outlined text-[17px]">add</span>
              New Chat
            </button>

            <div className="grid grid-cols-2 gap-1 p-1 rounded-lg" style={{ backgroundColor: '#e5e0cc' }}>
              {(Object.entries(MODE_SHORT) as [TutoringMode, string][]).map(([val, label]) => (
                <button
                  key={val}
                  onClick={() => setTutoringMode(val)}
                  title={TUTORING_MODE_LABELS[val]}
                  className="flex items-center gap-1.5 text-xs font-semibold py-2 px-2.5 rounded-md transition-all"
                  style={{
                    fontFamily: "'Patrick Hand', cursive",
                    backgroundColor: tutoringMode === val ? '#faf9f0' : 'transparent',
                    color: tutoringMode === val ? '#1a3a5c' : '#3d2c22',
                    boxShadow: tutoringMode === val ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                  }}
                >
                  <span className="material-symbols-outlined text-[14px]">{MODE_ICONS[val]}</span>
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
            {sessions.length === 0 && (
              <p className="text-xs text-on-surface-variant text-center mt-8">No conversations yet</p>
            )}
            {sessions.map((session) => (
              <div
                key={session.sessionId}
                onClick={() => loadSession(session.sessionId)}
                className="group flex items-start justify-between p-3 rounded-lg cursor-pointer transition-all"
                style={{
                  backgroundColor: currentSessionId === session.sessionId ? 'rgba(26,58,92,0.1)' : 'transparent',
                  color: currentSessionId === session.sessionId ? '#1a3a5c' : '#1c1410',
                  fontFamily: "'Patrick Hand', cursive",
                }}
              >
                <div className="flex-1 min-w-0 mr-1">
                  <p className="text-sm font-semibold truncate">{session.title || 'Untitled'}</p>
                  <p className="text-xs text-on-surface-variant mt-0.5">
                    {session.lastMessageAt
                      ? formatDate(session.lastMessageAt)
                      : formatDate(session.createdAt)}
                  </p>
                </div>
                <button
                  onClick={(e) => deleteSession(session.sessionId, e)}
                  className="opacity-0 group-hover:opacity-100 text-on-surface-variant hover:text-error transition-all p-1 rounded-lg hover:bg-error/10 flex-shrink-0 mt-0.5"
                  title="Delete conversation"
                >
                  <span className="material-symbols-outlined text-[14px]">close</span>
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* Main chat area */}
        <div className="flex-1 flex flex-col min-w-0" style={{ backgroundColor: '#faf9f0' }}>

          <div className="flex-1 min-h-0 overflow-y-auto px-5 lg:px-8 py-6">
            {!currentSessionId && !loadingSession && (
              <div className="h-full flex flex-col items-center justify-center text-center">
                <div className="w-16 h-16 rounded-2xl bg-primary/10 flex items-center justify-center mb-5">
                  <span className="material-symbols-outlined text-primary text-3xl">chat</span>
                </div>
                <p className="text-lg font-bold text-on-surface mb-1">Start a conversation</p>
                <p className="text-sm text-on-surface-variant max-w-xs leading-relaxed">
                  Ask anything about your study materials. StudyForesight uses your uploaded documents to answer.
                </p>
                <button onClick={startNewSession} className="btn btn-primary btn-md mt-6">
                  <span className="material-symbols-outlined text-[17px]">add</span>
                  New Chat
                </button>
              </div>
            )}

            {loadingSession && (
              <div className="h-full flex items-center justify-center">
                <div className="spinner" />
              </div>
            )}

            {!loadingSession && currentSessionId && messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center">
                <span className="material-symbols-outlined text-4xl text-on-surface-variant/20 block mb-3">
                  chat_bubble_outline
                </span>
                <p className="text-sm font-semibold text-on-surface-variant">Session ready</p>
                <p className="text-xs text-on-surface-variant/60 mt-1">
                  Mode: {TUTORING_MODE_LABELS[tutoringMode]}
                </p>
              </div>
            )}

            {!loadingSession && hiddenEarlierCount > 0 && (
              <button
                type="button"
                onClick={() => setShowEarlier(true)}
                className="mx-auto my-3 px-3 py-1.5 text-xs rounded-full border border-outline-variant/40 bg-surface-container-low hover:bg-surface-container transition-colors"
              >
                Show {hiddenEarlierCount} earlier message{hiddenEarlierCount === 1 ? '' : 's'}
              </button>
            )}

            {!loadingSession && visibleMessages.map((msg) => (
              <MessageBubble
                key={msg.messageId}
                message={msg}
                onFollowUp={(q) => setInput(q)}
                onFlashcardSaved={showToast}
              />
            ))}

            {loading && (
              <div className="flex justify-start mb-5">
                <div className="bg-surface-container-low rounded-2xl rounded-tl-sm shadow-sm border border-outline-variant/20">
                  <TypingIndicator />
                </div>
              </div>
            )}

            {error && (
              <div className="mb-5 flex items-center gap-2 rounded-xl bg-error-container/20 border border-error/15 px-4 py-3">
                <span className="material-symbols-outlined text-error text-[17px]">error</span>
                <p className="text-sm text-on-surface">{error}</p>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input bar */}
          <div className="flex-shrink-0 p-4" style={{ borderTop: '1px solid rgba(147,197,253,0.4)', backgroundColor: '#faf9f0', backgroundImage: 'repeating-linear-gradient(to bottom, transparent 0px, transparent 31px, rgba(147,197,253,0.3) 31px, rgba(147,197,253,0.3) 32px)' }}>
            <div className="max-w-4xl mx-auto">
              <div className="flex items-end gap-3 p-3 transition-all" style={{ backgroundColor: '#fffef8', border: '1px solid #d4cdb8', borderRadius: 3, boxShadow: '2px 3px 6px rgba(0,0,0,0.07)' }}>
                <textarea
                  id="chat-message"
                  name="chat-message"
                  ref={textareaRef}
                  value={input}
                  onChange={e => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={`Ask about your study materials… (${TUTORING_MODE_LABELS[tutoringMode]} mode)`}
                  disabled={loading}
                  rows={2}
                  maxLength={1000}
                  className="flex-1 resize-none bg-transparent text-sm focus:outline-none disabled:opacity-50 leading-relaxed"
                  style={{ color: '#1c1410', fontFamily: "'Patrick Hand', cursive", minHeight: '48px', maxHeight: '144px' }}
                />
                <div className="flex items-center gap-2 flex-shrink-0">
                  <span className={`text-xs pointer-events-none ${input.length >= 950 ? 'text-error' : 'text-on-surface-variant/40'}`}>
                    {input.length}/1000
                  </span>
                  <button
                    onClick={sendMessage}
                    disabled={loading || !input.trim()}
                    className="p-2.5 bg-primary hover:opacity-90 text-on-primary rounded-xl disabled:opacity-40 transition-all active:scale-[0.97]"
                    title="Send message (Enter)"
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" className="w-4 h-4">
                      <path d="M3.478 2.405a.75.75 0 00-.926.94l2.432 7.905H13.5a.75.75 0 010 1.5H4.984l-2.432 7.905a.75.75 0 00.926.94 60.519 60.519 0 0018.445-8.986.75.75 0 000-1.218A60.517 60.517 0 003.478 2.405z" />
                    </svg>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Insights panel */}
        {showInsights && (
          <InsightsPanel
            difficulty={difficulty}
            gapReport={gapReport}
            onAskQuestion={(q) => setInput(q)}
          />
        )}

      </div>
    </Layout>
  );
};
