import { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { useEditor } from '@tiptap/react';
import StarterKit from '@tiptap/starter-kit';
import Collaboration from '@tiptap/extension-collaboration';
import Mathematics from '@tiptap/extension-mathematics';
import * as Y from 'yjs';
import { WebsocketProvider } from 'y-websocket';
import 'katex/dist/katex.min.css';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import type { EditorDoc, EditorDocSummary, CoachTurn } from '../types';
import {
  CURSOR_COLORS,
  FORMAT_PRESETS,
  countWords,
  debounce,
  useSaplingGrammar,
  SharePanel,
  CoachSidebar,
} from '../features/study-docs/index';
import { DocListPanel } from '../features/study-docs/DocListPanel';
import { EditorArea } from '../features/study-docs/EditorArea';
import { EditorStyles } from '../features/study-docs/EditorStyles';

export const StudyDocs = () => {
  const { docId: routeDocId } = useParams<{ docId?: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user, getToken } = useAuth();

  const [docs, setDocs] = useState<EditorDocSummary[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(true);

  const [activeDoc, setActiveDoc] = useState<EditorDoc | null>(null);
  const [loadingDoc, setLoadingDoc] = useState(false);
  const [saveStatus, setSaveStatus] = useState<'saved' | 'saving' | 'unsaved'>('saved');
  const [titleInput, setTitleInput] = useState('');
  // Live word count — updated on every keystroke via onUpdate. Falls back to
  // the persisted activeDoc.wordCount until the editor mounts.
  const [liveWordCount, setLiveWordCount] = useState<number | null>(null);

  const [shareOpen, setShareOpen] = useState(false);

  const [coachOpen, setCoachOpen] = useState(false);
  const [coachHistory, setCoachHistory] = useState<CoachTurn[]>([]);
  const [coachInput, setCoachInput] = useState('');
  const [coachLoading, setCoachLoading] = useState(false);
  const coachEndRef = useRef<HTMLDivElement>(null);
  const streamAbortRef = useRef<AbortController | null>(null);

  const [grammarEnabled, setGrammarEnabled] = useState(false);

  const [presetOpen, setPresetOpen] = useState(false);

  // Eagerly create one Y.Doc per route so Collaboration is always available
  // when the editor mounts. Without this the editor's first render had neither
  // StarterKit history (disabled) nor Collaboration history (ref still null),
  // so editor.can().undo was undefined and the toolbar crashed.
  const ydoc = useMemo(() => new Y.Doc(), [routeDocId]);
  const providerRef = useRef<WebsocketProvider | null>(null);

  const shareToken = searchParams.get('token');
  useEffect(() => {
    if (!shareToken) return;
    api
      .getDocByShareToken(shareToken)
      .then((doc) => {
        navigate(`/docs/${doc.docId}`, { replace: true });
      })
      .catch(() => navigate('/docs'));
  }, [shareToken, navigate]);

  useEffect(() => {
    api
      .listEditorDocs()
      .then(setDocs)
      .catch(() => {})
      .finally(() => setLoadingDocs(false));
  }, []);

  const destroyProvider = useCallback(() => {
    if (providerRef.current) {
      providerRef.current.destroy();
      providerRef.current = null;
    }
    // ydoc is owned by useMemo and replaced when routeDocId changes — React
    // garbage-collects the previous instance, so no manual destroy needed.
  }, []);

  useEffect(() => {
    if (!routeDocId) {
      setActiveDoc(null);
      destroyProvider();
      return;
    }
    setLoadingDoc(true);
    destroyProvider();

    api
      .getEditorDoc(routeDocId)
      .then(async (doc) => {
        setActiveDoc(doc);
        setTitleInput(doc.title);
        setLiveWordCount(null); // fall back to persisted count until editor mounts
        setCoachHistory([]);

        const token = await getToken();
        if (token) {
          const provider = new WebsocketProvider(api.getCollabWsBaseUrl(), doc.docId, ydoc, {
            connect: true,
            params: { token },
          });
          providerRef.current = provider;

          const colorIdx = Math.abs((user?.firstName ?? 'A').charCodeAt(0)) % CURSOR_COLORS.length;
          provider.awareness.setLocalStateField('user', {
            name: user?.firstName ?? 'Anonymous',
            color: CURSOR_COLORS[colorIdx],
          });
        }
      })
      .catch(() => navigate('/docs'))
      .finally(() => setLoadingDoc(false));

    return destroyProvider;
  }, [routeDocId, navigate, destroyProvider, getToken, user?.firstName, ydoc]);

  const isReadOnly = activeDoc?.myPermission === 'viewer';

  const editor = useEditor(
    {
      extensions: [
        StarterKit.configure({ undoRedo: false }),
        Mathematics,
        // Always include Collaboration so the Yjs UndoManager is registered
        // on first render — that's what backs editor.can().undo().
        Collaboration.configure({ document: ydoc }),
      ],
      // editable is mutated imperatively below via editor.setEditable() so
      // that flipping read-only doesn't recreate the editor (recreating with
      // an active Collaboration plugin throws "Cannot read properties of
      // undefined (reading 'doc')" inside ProseMirror state migration).
      editable: !isReadOnly,
      onUpdate: ({ editor: ed }) => {
        const text = ed.getText();
        setLiveWordCount(countWords(text));
        setSaveStatus('unsaved');
        debouncedSave(text, ed.getJSON());
      },
    },
    // Recreate the editor only when navigating between docs. The fresh ydoc
    // from useMemo per routeDocId triggers a clean rebuild. Other changes
    // (read-only flag, provider readiness for cursors) are handled
    // imperatively or deferred to the next route change.
    [routeDocId, ydoc],
  );

  // Keep editor.editable in sync with permission changes without recreating.
  useEffect(() => {
    editor?.setEditable(!isReadOnly);
  }, [editor, isReadOnly]);

  useSaplingGrammar(editor?.view.dom as HTMLElement | null, grammarEnabled && !isReadOnly);

  // eslint-disable-next-line react-hooks/exhaustive-deps
  const debouncedSave = useCallback(
    debounce((text: string, json: Record<string, unknown>) => {
      if (!activeDoc || isReadOnly) return;
      setSaveStatus('saving');
      api
        .saveEditorDoc(activeDoc.docId, {
          contentJson: json,
          contentText: text,
          wordCount: countWords(text),
        })
        .then((saved) => {
          setActiveDoc(saved);
          setDocs((prev) =>
            prev.map((d) =>
              d.docId === saved.docId
                ? {
                    docId: saved.docId,
                    title: saved.title,
                    wordCount: saved.wordCount,
                    updatedAt: saved.updatedAt,
                    ownerUserId: saved.ownerUserId,
                    myPermission: saved.myPermission,
                  }
                : d,
            ),
          );
          setSaveStatus('saved');
        })
        .catch(() => setSaveStatus('unsaved'));
    }, 1500),
    [activeDoc?.docId, isReadOnly], // eslint-disable-line react-hooks/exhaustive-deps
  );

  const handleTitleBlur = () => {
    if (!activeDoc || isReadOnly || titleInput === activeDoc.title) return;
    api.saveEditorDoc(activeDoc.docId, { title: titleInput }).then((saved) => {
      setActiveDoc(saved);
      setDocs((prev) =>
        prev.map((d) => (d.docId === saved.docId ? { ...d, title: saved.title } : d)),
      );
    });
  };

  const handleNewDoc = async () => {
    const doc = await api.createEditorDoc('Untitled');
    setDocs((prev) => [
      {
        docId: doc.docId,
        title: doc.title,
        wordCount: 0,
        updatedAt: doc.updatedAt,
        ownerUserId: doc.ownerUserId,
        myPermission: 'owner',
      },
      ...prev,
    ]);
    navigate(`/docs/${doc.docId}`);
  };

  const handleDeleteDoc = async (docId: string) => {
    await api.deleteEditorDoc(docId);
    setDocs((prev) => prev.filter((d) => d.docId !== docId));
    if (activeDoc?.docId === docId) {
      setActiveDoc(null);
      navigate('/docs');
    }
  };

  const applyPreset = async (preset: (typeof FORMAT_PRESETS)[number]) => {
    if (!activeDoc || isReadOnly) return;
    setPresetOpen(false);
    editor?.commands.setContent(preset.content as Parameters<typeof editor.commands.setContent>[0]);
    const text = editor?.getText() ?? '';
    const json = editor?.getJSON() ?? {};
    setSaveStatus('saving');
    try {
      const saved = await api.saveEditorDoc(activeDoc.docId, {
        contentJson: json,
        contentText: text,
        wordCount: countWords(text),
      });
      setActiveDoc(saved);
    } catch {
      /* auto-save will retry */
    }
    setSaveStatus('saved');
  };

  const sendCoachMessage = () => {
    if (!coachInput.trim() || !activeDoc || coachLoading) return;

    streamAbortRef.current?.abort();

    const userMsg: CoachTurn = { role: 'user', content: coachInput.trim() };
    const historySnapshot = [...coachHistory];
    const newHistory = [...historySnapshot, userMsg];
    setCoachHistory(newHistory);
    setCoachInput('');
    setCoachLoading(true);

    const selection = editor?.state.selection
      ? editor.state.doc.textBetween(editor.state.selection.from, editor.state.selection.to, ' ') ||
        undefined
      : undefined;

    let assistantText = '';
    setCoachHistory([...newHistory, { role: 'assistant', content: '' }]);

    const ctrl = api.streamCoachMessage(
      activeDoc.docId,
      { message: userMsg.content, selection, conversationHistory: historySnapshot },
      (token) => {
        assistantText += token;
        setCoachHistory((prev) => {
          const copy = [...prev];
          copy[copy.length - 1] = { role: 'assistant', content: assistantText };
          return copy;
        });
      },
      () => {
        setCoachLoading(false);
        streamAbortRef.current = null;
      },
      (_err) => {
        setCoachHistory((prev) => {
          const copy = [...prev];
          copy[copy.length - 1] = { role: 'assistant', content: '⚠️ Coach unavailable right now.' };
          return copy;
        });
        setCoachLoading(false);
        streamAbortRef.current = null;
      },
    );
    streamAbortRef.current = ctrl;
  };

  useEffect(() => {
    coachEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [coachHistory, coachLoading]);

  return (
    <Layout>
      {shareOpen && activeDoc && (
        <SharePanel
          doc={activeDoc}
          onClose={() => setShareOpen(false)}
          onDocUpdated={(updated) => setActiveDoc(updated)}
        />
      )}

      <div style={{ display: 'flex', gap: 0, height: 'calc(100vh - 112px)', overflow: 'hidden' }}>
        <DocListPanel
          loadingDocs={loadingDocs}
          docs={docs}
          activeDoc={activeDoc}
          onNewDoc={handleNewDoc}
          onSelect={(docId) => navigate(`/docs/${docId}`)}
          onDelete={handleDeleteDoc}
        />

        <div
          style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
            minWidth: 0,
          }}
        >
          <EditorArea
            activeDoc={activeDoc}
            editor={editor}
            isReadOnly={isReadOnly}
            loadingDoc={loadingDoc}
            titleInput={titleInput}
            onTitleChange={setTitleInput}
            onTitleBlur={handleTitleBlur}
            presetOpen={presetOpen}
            setPresetOpen={setPresetOpen}
            applyPreset={applyPreset}
            grammarEnabled={grammarEnabled}
            setGrammarEnabled={setGrammarEnabled}
            liveWordCount={liveWordCount}
            saveStatus={saveStatus}
            coachOpen={coachOpen}
            onShareClick={() => setShareOpen(true)}
            onCoachToggle={() => setCoachOpen((p) => !p)}
            onNewDoc={handleNewDoc}
          />
        </div>

        {coachOpen && activeDoc && (
          <CoachSidebar
            coachHistory={coachHistory}
            coachLoading={coachLoading}
            coachInput={coachInput}
            setCoachInput={setCoachInput}
            onSend={sendCoachMessage}
            onClose={() => setCoachOpen(false)}
            coachEndRef={coachEndRef}
          />
        )}
      </div>

      <EditorStyles />
    </Layout>
  );
};
