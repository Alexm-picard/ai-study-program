import { useState, useEffect, useRef } from 'react';
import DOMPurify from 'dompurify';
import { api } from '../../lib/api';
import type { Document } from '../../types';

// DOCX previews are mammoth-rendered HTML from user-uploaded documents.
// Mammoth is well-behaved but the source is untrusted, so strip any
// scriptable or network-fetching constructs before rendering.
const DOCX_SANITIZE_CONFIG = {
  ALLOWED_TAGS: [
    'p',
    'br',
    'strong',
    'em',
    'u',
    's',
    'sub',
    'sup',
    'ul',
    'ol',
    'li',
    'blockquote',
    'h1',
    'h2',
    'h3',
    'h4',
    'h5',
    'h6',
    'table',
    'thead',
    'tbody',
    'tr',
    'th',
    'td',
    'span',
    'div',
  ],
  ALLOWED_ATTR: ['class', 'style'],
  FORBID_ATTR: ['onerror', 'onload', 'onclick', 'src', 'href'],
  FORBID_TAGS: ['script', 'style', 'iframe', 'object', 'embed', 'link', 'img'],
};

// ── Helpers ───────────────────────────────────────────────────────────────

// Retro sticky-note colors for file type badges
const FILE_META: Record<
  string,
  {
    icon: string;
    bg: string;
    text: string;
    label: string;
    retroBadgeBg: string;
    retroBadgeColor: string;
  }
> = {
  PDF: {
    icon: 'picture_as_pdf',
    bg: 'bg-error-container',
    text: 'text-error',
    label: 'PDF',
    retroBadgeBg: 'var(--retro-sticky-pink)',
    retroBadgeColor: '#7f1d1d',
  },
  DOCX: {
    icon: 'description',
    bg: 'bg-primary-container',
    text: 'text-on-primary-container',
    label: 'DOCX',
    retroBadgeBg: 'var(--retro-sticky-blue)',
    retroBadgeColor: 'var(--retro-navy)',
  },
  IMAGE: {
    icon: 'image',
    bg: 'bg-tertiary-container',
    text: 'text-on-tertiary-container',
    label: 'IMG',
    retroBadgeBg: '#bbf7d0',
    retroBadgeColor: '#14532d',
  },
  AUDIO: {
    icon: 'audio_file',
    bg: 'bg-secondary-container',
    text: 'text-on-secondary-container',
    label: 'MP3',
    retroBadgeBg: '#ddd6fe',
    retroBadgeColor: '#4c1d95',
  },
  TXT: {
    icon: 'article',
    bg: 'bg-surface-container',
    text: 'text-on-surface-variant',
    label: 'TXT',
    retroBadgeBg: 'var(--retro-sticky-yellow)',
    retroBadgeColor: '#713f12',
  },
};

// Graph paper card style
export const graphCardStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-graph-bg)',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 3,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.08)',
};

const STATUS_META: Record<string, { chip: string; icon: string; label: string }> = {
  COMPLETED: { chip: 'chip-success', icon: 'check_circle', label: 'Ready' },
  PROCESSING: { chip: 'chip-warning', icon: 'hourglass_top', label: 'Processing' },
  PENDING: { chip: 'chip-info', icon: 'schedule', label: 'Pending' },
  FAILED: { chip: 'chip-error', icon: 'error', label: 'Failed' },
};

export function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return Math.round((bytes / Math.pow(k, i)) * 10) / 10 + ' ' + sizes[i];
}

export function timeAgo(dateStr: string): string {
  const parsed = new Date(dateStr.endsWith('Z') ? dateStr : dateStr + 'Z');
  const diff = Math.max(0, Date.now() - parsed.getTime());
  const days = Math.floor(diff / 86400000);
  if (days === 0) return 'Today';
  if (days === 1) return 'Yesterday';
  if (days < 7) return `${days} days ago`;
  return parsed.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

// ── PDF thumbnail renderer (lazy-imported to keep initial bundle small) ───

async function renderPdfThumbnail(url: string): Promise<string | null> {
  try {
    const pdfjsLib = await import('pdfjs-dist');
    pdfjsLib.GlobalWorkerOptions.workerSrc = new URL(
      'pdfjs-dist/build/pdf.worker.min.mjs',
      import.meta.url,
    ).toString();
    const pdf = await pdfjsLib.getDocument({ url, withCredentials: false }).promise;
    const page = await pdf.getPage(1);
    const viewport = page.getViewport({ scale: 1 });
    const scale = 320 / viewport.width;
    const scaled = page.getViewport({ scale });
    const canvas = document.createElement('canvas');
    canvas.width = scaled.width;
    canvas.height = scaled.height;
    await page.render({ canvas, canvasContext: canvas.getContext('2d')!, viewport: scaled })
      .promise;
    return canvas.toDataURL('image/jpeg', 0.85);
  } catch {
    return null;
  }
}

// ── File card ─────────────────────────────────────────────────────────────

export function FileCard({
  doc,
  retrying,
  driveConnected,
  onDelete,
  onRetry,
}: {
  doc: Document;
  retrying: string | null;
  driveConnected: boolean;
  onDelete: (id: string) => void;
  onRetry: (id: string) => void;
}) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [docxHtml, setDocxHtml] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  // Fallbacks to known-present literal keys — the non-null assertions are
  // safe because FILE_META.TXT / STATUS_META.PENDING are defined above.
  const meta = FILE_META[doc.fileType] ?? FILE_META['TXT']!;
  const status = STATUS_META[doc.processingStatus] ?? STATUS_META['PENDING']!;
  const isProcessing = doc.processingStatus === 'PROCESSING' || doc.processingStatus === 'PENDING';

  // Drive-imported docs use Drive thumbnail when connected; others use native preview
  const useDrivePreview = driveConnected && !!doc.driveFileId;
  const canNativePreview =
    !useDrivePreview &&
    doc.processingStatus === 'COMPLETED' &&
    (doc.fileType === 'IMAGE' || doc.fileType === 'PDF');
  const canDocxPreview =
    !useDrivePreview && doc.processingStatus === 'COMPLETED' && doc.fileType === 'DOCX';

  // Close menu on outside click
  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    }
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  // Lazy-load Drive thumbnail
  useEffect(() => {
    if (!useDrivePreview) return;
    const observer = new IntersectionObserver(
      async ([entry]) => {
        if (!entry || !entry.isIntersecting) return;
        observer.disconnect();
        setPreviewLoading(true);
        try {
          const { thumbnailLink } = await api.getDriveThumbnail(doc.driveFileId!);
          if (thumbnailLink) setPreviewUrl(thumbnailLink);
        } catch {
          // fall through — icon fallback remains
        } finally {
          setPreviewLoading(false);
        }
      },
      { rootMargin: '150px' },
    );
    if (cardRef.current) observer.observe(cardRef.current);
    return () => observer.disconnect();
  }, [doc.driveFileId, useDrivePreview]);

  // Lazy-load DOCX HTML preview
  useEffect(() => {
    if (!canDocxPreview) return;
    const observer = new IntersectionObserver(
      async ([entry]) => {
        if (!entry || !entry.isIntersecting) return;
        observer.disconnect();
        setPreviewLoading(true);
        try {
          const data = await api.getDocumentPreview(doc.documentId);
          if (data.status === 'completed' && data.previewType === 'html' && data.preview) {
            const raw = data.preview.content as string;
            setDocxHtml(DOMPurify.sanitize(raw, DOCX_SANITIZE_CONFIG));
          }
        } catch {
          // best-effort; icon fallback remains
        } finally {
          setPreviewLoading(false);
        }
      },
      { rootMargin: '150px' },
    );
    if (cardRef.current) observer.observe(cardRef.current);
    return () => observer.disconnect();
  }, [doc.documentId, canDocxPreview]);

  // Lazy-load native preview (signed URL / PDF render) when Drive not in use
  useEffect(() => {
    if (!canNativePreview) return;
    const observer = new IntersectionObserver(
      async ([entry]) => {
        if (!entry || !entry.isIntersecting) return;
        observer.disconnect();
        setPreviewLoading(true);
        try {
          const { signedUrl } = await api.getDocumentDownloadUrl(doc.documentId);
          if (doc.fileType === 'PDF') {
            const dataUrl = await renderPdfThumbnail(signedUrl);
            setPreviewUrl(dataUrl);
          } else {
            setPreviewUrl(signedUrl);
          }
        } catch {
          // preview is best-effort; icon fallback remains
        } finally {
          setPreviewLoading(false);
        }
      },
      { rootMargin: '150px' },
    );
    if (cardRef.current) observer.observe(cardRef.current);
    return () => observer.disconnect();
  }, [doc.documentId, canNativePreview, doc.fileType]);

  return (
    <div
      ref={cardRef}
      className="group relative overflow-hidden flex flex-col transition-all duration-200 hover:shadow-md sticky-wiggle"
      style={graphCardStyle}
    >
      {/* Thumbnail */}
      <div
        className={`${previewUrl || docxHtml ? 'bg-surface' : meta.bg} flex items-center justify-center h-32 flex-shrink-0 relative overflow-hidden`}
      >
        {previewUrl ? (
          <img src={previewUrl} alt={doc.title} className="w-full h-full object-cover" />
        ) : docxHtml ? (
          <div
            className="w-full h-full overflow-hidden px-2 pt-2 text-[6px] leading-[1.3] text-on-surface select-none pointer-events-none origin-top-left"
            style={{ transform: 'scale(1)', maxHeight: '100%' }}
            dangerouslySetInnerHTML={{ __html: docxHtml }}
          />
        ) : previewLoading ? (
          <div className="w-full h-full skeleton" />
        ) : (
          <span className={`material-symbols-outlined text-5xl ${meta.text}`}>{meta.icon}</span>
        )}

        {/* Status chip */}
        <span
          className={`absolute top-2 right-2 inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-tight ${status.chip}`}
        >
          {isProcessing ? (
            <span className="w-1.5 h-1.5 rounded-full bg-current animate-pulse inline-block" />
          ) : (
            <span className="material-symbols-outlined text-[11px]">{status.icon}</span>
          )}
          {status.label}
        </span>

        {/* File type badge */}
        <span
          className="absolute bottom-2 left-2 text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded backdrop-blur-sm"
          style={
            previewUrl || docxHtml
              ? {
                  backgroundColor: 'rgba(250,249,240,0.85)',
                  color: 'var(--retro-ink)',
                  border: '1px solid rgba(212,205,184,0.5)',
                }
              : {
                  backgroundColor: meta.retroBadgeBg,
                  color: meta.retroBadgeColor,
                  borderRadius: 2,
                  boxShadow: '1px 1px 3px rgba(0,0,0,0.12)',
                }
          }
        >
          {meta.label}
        </span>
      </div>

      {/* Info */}
      <div className="p-3.5 flex flex-col gap-1.5 flex-1">
        <p
          className="text-sm font-semibold text-on-surface truncate leading-snug"
          title={doc.title}
        >
          {doc.title}
        </p>
        {doc.errorMessage && <p className="text-xs text-error truncate">{doc.errorMessage}</p>}
        <div className="flex items-center justify-between mt-auto pt-1">
          <span className="text-xs text-on-surface-variant">{formatBytes(doc.fileSize)}</span>
          <span className="text-xs text-on-surface-variant">{timeAgo(doc.createdAt)}</span>
        </div>
      </div>

      {/* Kebab menu */}
      <div
        ref={menuRef}
        className="absolute top-2 left-2 opacity-0 group-hover:opacity-100 transition-opacity"
      >
        <button
          onClick={() => setMenuOpen((p) => !p)}
          className="w-7 h-7 bg-surface/90 backdrop-blur-sm rounded-lg shadow flex items-center justify-center text-on-surface-variant hover:text-primary transition-colors"
        >
          <span className="material-symbols-outlined text-[18px]">more_vert</span>
        </button>
        {menuOpen && (
          <div
            className="absolute top-8 left-0 rounded-xl shadow-2xl py-1 w-36 z-20"
            style={{ backgroundColor: 'var(--retro-paper-dark)', border: '1px solid #d4cdb8' }}
          >
            {(doc.processingStatus === 'FAILED' || doc.processingStatus === 'PENDING') && (
              <button
                onClick={() => {
                  onRetry(doc.documentId);
                  setMenuOpen(false);
                }}
                disabled={retrying === doc.documentId}
                className="w-full flex items-center gap-2 px-3 py-2 text-sm text-on-surface hover:bg-surface-container transition-colors disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[15px]">refresh</span>
                {retrying === doc.documentId ? 'Retrying…' : 'Retry'}
              </button>
            )}
            <button
              onClick={() => {
                onDelete(doc.documentId);
                setMenuOpen(false);
              }}
              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-error hover:bg-error/5 transition-colors"
            >
              <span className="material-symbols-outlined text-[15px]">delete</span>
              Delete
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────

export type SortKey = 'date' | 'name' | 'size' | 'type';

export const SORT_OPTIONS: { key: SortKey; icon: string; label: string }[] = [
  { key: 'date', icon: 'schedule', label: 'Newest' },
  { key: 'name', icon: 'sort_by_alpha', label: 'Name' },
  { key: 'size', icon: 'data_usage', label: 'Size' },
  { key: 'type', icon: 'category', label: 'Type' },
];
