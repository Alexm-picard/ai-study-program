import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../lib/api';
import { apiErrorMessage } from '../lib/apiError';
import { querySchema } from '../lib/validation';
import type { ChatSession, ChatMessage } from '../types';
import { Layout } from '../components/Layout';
import type { TutoringMode } from '../features/study/index';
import { TUTORING_MODE_LABELS, MODE_PARAM_MAP, InsightsPanel } from '../features/study/index';
import { SessionList } from '../features/study/SessionList';
import { ChatComposer } from '../features/study/ChatComposer';
import { MessageList } from '../features/study/MessageList';
import {
  InlineToast,
  InsightsToggleButton,
  formatRelativeTime,
} from '../features/study/StudyChrome';
import { useInsightsData } from '../features/study/useInsightsData';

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
  const { gapReport, difficulty } = useInsightsData();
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
    api
      .listChatSessions()
      .then((data: ChatSession[]) => {
        setSessions(data);
        if (sessionParam && data.some((s: ChatSession) => s.sessionId === sessionParam)) {
          loadSession(sessionParam);
        } else {
          const first = data[0];
          if (first) loadSession(first.sessionId);
        }
      })
      .catch(() => {});
  }, [loadSession, sessionParam]);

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
            : s,
        ),
      );
    } catch (err: unknown) {
      setError(apiErrorMessage(err, 'Failed to send message'));
    } finally {
      setLoading(false);
    }
  };

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(''), 3000);
  };

  return (
    <Layout>
      <InlineToast message={toast} />
      <InsightsToggleButton open={showInsights} onToggle={() => setShowInsights((v) => !v)} />

      <div className="flex h-[calc(100vh-7.5rem)] -mx-5 lg:-mx-8 -mb-12 overflow-hidden">
        <SessionList
          sessions={sessions}
          currentSessionId={currentSessionId}
          tutoringMode={tutoringMode}
          onSelectSession={loadSession}
          onDeleteSession={deleteSession}
          onStartNewSession={startNewSession}
          onChangeMode={setTutoringMode}
          formatDate={formatRelativeTime}
        />

        {/* Main chat area */}
        <div
          className="flex-1 flex flex-col min-w-0"
          style={{ backgroundColor: 'var(--retro-cream)' }}
        >
          <MessageList
            currentSessionId={currentSessionId}
            loadingSession={loadingSession}
            loading={loading}
            messages={messages}
            visibleMessages={visibleMessages}
            hiddenEarlierCount={hiddenEarlierCount}
            tutoringMode={tutoringMode}
            error={error}
            onStartNewSession={startNewSession}
            onShowEarlier={() => setShowEarlier(true)}
            onFollowUp={(q) => setInput(q)}
            onFlashcardSaved={showToast}
            messagesEndRef={messagesEndRef}
          />

          <ChatComposer
            value={input}
            onChange={setInput}
            onSend={sendMessage}
            tutoringMode={tutoringMode}
            loading={loading}
            textareaRef={textareaRef}
          />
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
