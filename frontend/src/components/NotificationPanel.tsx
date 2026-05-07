import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import type { Document, Flashcard } from '../types/index';

/**
 * Notification dropdown shown when the bell icon in the Layout header is
 * clicked. Extracted from Layout.tsx so the header can stay under the
 * project's component-size budget. Own concerns:
 *
 * - Fetch due flashcards + processing documents on mount (best-effort).
 * - Render a "caught up" empty state when both are empty.
 * - Navigate + close the panel on item click.
 */
export function NotificationPanel({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [dueCards, setDueCards] = useState<Flashcard[]>([]);
  const [docs, setDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    Promise.allSettled([
      api.getDueFlashcards(100, { signal: controller.signal }),
      api.getDocuments(1, 10, undefined, { signal: controller.signal }),
    ]).then(([cardsRes, docsRes]) => {
      if (controller.signal.aborted) return;
      if (cardsRes.status === 'fulfilled') setDueCards(cardsRes.value);
      if (docsRes.status === 'fulfilled') setDocs(docsRes.value.documents);
      setLoading(false);
    });
    return () => controller.abort();
  }, []);

  const processing = docs.filter(
    (d) => d.processingStatus === 'PROCESSING' || d.processingStatus === 'PENDING',
  );
  const hasItems = dueCards.length > 0 || processing.length > 0;

  return (
    <div
      className="absolute right-0 top-11 w-80 rounded-xl shadow-2xl z-50 overflow-hidden"
      style={{ backgroundColor: 'var(--retro-paper-dark)', border: '1px solid var(--retro-tan)' }}
      role="dialog"
      aria-label="Notifications"
    >
      <div
        className="px-4 py-3 flex justify-between items-center"
        style={{ borderBottom: '1px solid var(--retro-tan)' }}
      >
        <h3 className="text-sm font-semibold retro-heading">Notifications</h3>
        {hasItems && (
          <span className="text-xs text-on-surface-variant">
            {dueCards.length + processing.length} pending
          </span>
        )}
      </div>
      {loading ? (
        <div className="p-5 space-y-3">
          {[1, 2].map((i) => (
            <div key={i} className="skeleton h-12 w-full" />
          ))}
        </div>
      ) : !hasItems ? (
        <div className="p-8 text-center">
          <span
            className="material-symbols-outlined text-3xl text-on-surface-variant/30 block mb-2"
            style={{ fontVariationSettings: "'FILL' 1" }}
            aria-hidden="true"
          >
            check_circle
          </span>
          <p className="text-sm font-semibold text-on-surface">All caught up</p>
          <p className="text-xs text-on-surface-variant mt-1">No pending reviews or documents.</p>
        </div>
      ) : (
        <div
          className="divide-y max-h-72 overflow-y-auto"
          style={{ borderColor: 'var(--retro-tan)' }}
        >
          {dueCards.length > 0 && (
            <button
              onClick={() => {
                navigate('/flashcards');
                onClose();
              }}
              className="w-full flex items-start gap-3 p-4 hover:bg-black/5 transition-colors text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-inset"
            >
              <div
                className="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 mt-0.5"
                style={{ backgroundColor: 'rgba(26,58,92,0.1)' }}
                aria-hidden="true"
              >
                <span
                  className="material-symbols-outlined text-[16px]"
                  style={{ color: 'var(--retro-navy)' }}
                >
                  quiz
                </span>
              </div>
              <div>
                <p className="text-sm font-medium text-on-surface">
                  {dueCards.length} card{dueCards.length !== 1 ? 's' : ''} due for review
                </p>
                <p className="text-xs text-on-surface-variant mt-0.5">
                  Start your spaced repetition session
                </p>
              </div>
            </button>
          )}
          {processing.map((doc) => (
            <div key={doc.documentId} className="flex items-start gap-3 p-4">
              <div
                className="w-8 h-8 rounded-lg bg-surface-container-high flex items-center justify-center flex-shrink-0 mt-0.5"
                aria-hidden="true"
              >
                <span className="material-symbols-outlined text-on-surface-variant text-[16px]">
                  hourglass_top
                </span>
              </div>
              <div className="min-w-0">
                <p className="text-sm font-medium text-on-surface truncate">{doc.title}</p>
                <p className="text-xs text-on-surface-variant mt-0.5">Processing…</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default NotificationPanel;
