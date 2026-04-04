import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import type { Document } from '../types';
import { Layout } from '../components/Layout';

// ── Helpers ───────────────────────────────────────────────────────────────

// Retro sticky-note colors for file type badges
const FILE_META: Record<string, { icon: string; bg: string; text: string; label: string; retroBadgeBg: string; retroBadgeColor: string }> = {
  PDF:   { icon: 'picture_as_pdf', bg: 'bg-error-container',     text: 'text-error',                  label: 'PDF',  retroBadgeBg: '#fda4af', retroBadgeColor: '#7f1d1d' },
  DOCX:  { icon: 'description',    bg: 'bg-primary-container',   text: 'text-on-primary-container',   label: 'DOCX', retroBadgeBg: '#bae6fd', retroBadgeColor: '#1a3a5c' },
  IMAGE: { icon: 'image',          bg: 'bg-tertiary-container',  text: 'text-on-tertiary-container',  label: 'IMG',  retroBadgeBg: '#bbf7d0', retroBadgeColor: '#14532d' },
  AUDIO: { icon: 'audio_file',     bg: 'bg-secondary-container', text: 'text-on-secondary-container', label: 'MP3',  retroBadgeBg: '#ddd6fe', retroBadgeColor: '#4c1d95' },
  TXT:   { icon: 'article',        bg: 'bg-surface-container',   text: 'text-on-surface-variant',     label: 'TXT',  retroBadgeBg: '#fef08a', retroBadgeColor: '#713f12' },
};

// Graph paper card style
const graphCardStyle: React.CSSProperties = {
  backgroundColor: '#f8f7ee',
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
  COMPLETED:  { chip: 'chip-success', icon: 'check_circle', label: 'Ready'      },
  PROCESSING: { chip: 'chip-warning', icon: 'hourglass_top',label: 'Processing' },
  PENDING:    { chip: 'chip-info',    icon: 'schedule',     label: 'Pending'    },
  FAILED:     { chip: 'chip-error',   icon: 'error',        label: 'Failed'     },
};

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return Math.round((bytes / Math.pow(k, i)) * 10) / 10 + ' ' + sizes[i];
}

function timeAgo(dateStr: string): string {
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
    await page.render({ canvas, canvasContext: canvas.getContext('2d')!, viewport: scaled }).promise;
    return canvas.toDataURL('image/jpeg', 0.85);
  } catch {
    return null;
  }
}

// ── File card ─────────────────────────────────────────────────────────────

function FileCard({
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
  const meta = FILE_META[doc.fileType] ?? FILE_META['TXT'];
  const status = STATUS_META[doc.processingStatus] ?? STATUS_META['PENDING'];
  const isProcessing = doc.processingStatus === 'PROCESSING' || doc.processingStatus === 'PENDING';

  // Drive-imported docs use Drive thumbnail when connected; others use native preview
  const useDrivePreview = driveConnected && !!doc.driveFileId;
  const canNativePreview = !useDrivePreview &&
    doc.processingStatus === 'COMPLETED' &&
    (doc.fileType === 'IMAGE' || doc.fileType === 'PDF');
  const canDocxPreview = !useDrivePreview &&
    doc.processingStatus === 'COMPLETED' &&
    doc.fileType === 'DOCX';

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
        if (!entry.isIntersecting) return;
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
        if (!entry.isIntersecting) return;
        observer.disconnect();
        setPreviewLoading(true);
        try {
          const data = await api.getDocumentPreview(doc.documentId);
          if (data.status === 'completed' && data.previewType === 'html' && data.preview) {
            setDocxHtml(data.preview.content as string);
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
        if (!entry.isIntersecting) return;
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
      <div className={`${previewUrl || docxHtml ? 'bg-surface' : meta.bg} flex items-center justify-center h-32 flex-shrink-0 relative overflow-hidden`}>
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
        <span className={`absolute top-2 right-2 inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-tight ${status.chip}`}>
          {isProcessing
            ? <span className="w-1.5 h-1.5 rounded-full bg-current animate-pulse inline-block" />
            : <span className="material-symbols-outlined text-[11px]">{status.icon}</span>}
          {status.label}
        </span>

        {/* File type badge */}
        <span
          className="absolute bottom-2 left-2 text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded backdrop-blur-sm"
          style={
            previewUrl || docxHtml
              ? { backgroundColor: 'rgba(250,249,240,0.85)', color: '#1c1410', border: '1px solid rgba(212,205,184,0.5)' }
              : { backgroundColor: meta.retroBadgeBg, color: meta.retroBadgeColor, borderRadius: 2, boxShadow: '1px 1px 3px rgba(0,0,0,0.12)' }
          }
        >
          {meta.label}
        </span>
      </div>

      {/* Info */}
      <div className="p-3.5 flex flex-col gap-1.5 flex-1">
        <p className="text-sm font-semibold text-on-surface truncate leading-snug" title={doc.title}>
          {doc.title}
        </p>
        {doc.errorMessage && (
          <p className="text-xs text-error truncate">{doc.errorMessage}</p>
        )}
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
          onClick={() => setMenuOpen(p => !p)}
          className="w-7 h-7 bg-surface/90 backdrop-blur-sm rounded-lg shadow flex items-center justify-center text-on-surface-variant hover:text-primary transition-colors"
        >
          <span className="material-symbols-outlined text-[18px]">more_vert</span>
        </button>
        {menuOpen && (
          <div className="absolute top-8 left-0 rounded-xl shadow-2xl py-1 w-36 z-20" style={{ backgroundColor: '#f5f3e8', border: '1px solid #d4cdb8' }}>
            {(doc.processingStatus === 'FAILED' || doc.processingStatus === 'PENDING') && (
              <button
                onClick={() => { onRetry(doc.documentId); setMenuOpen(false); }}
                disabled={retrying === doc.documentId}
                className="w-full flex items-center gap-2 px-3 py-2 text-sm text-on-surface hover:bg-surface-container transition-colors disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[15px]">refresh</span>
                {retrying === doc.documentId ? 'Retrying…' : 'Retry'}
              </button>
            )}
            <button
              onClick={() => { onDelete(doc.documentId); setMenuOpen(false); }}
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

type SortKey = 'date' | 'name' | 'size' | 'type';

const SORT_OPTIONS: { key: SortKey; icon: string; label: string }[] = [
  { key: 'date', icon: 'schedule',      label: 'Newest' },
  { key: 'name', icon: 'sort_by_alpha', label: 'Name'   },
  { key: 'size', icon: 'data_usage',    label: 'Size'   },
  { key: 'type', icon: 'category',      label: 'Type'   },
];

export const Documents = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [documents, setDocuments] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [retrying, setRetrying] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [dragActive, setDragActive] = useState(false);
  const [searchQuery, setSearchQuery] = useState(() => searchParams.get('q') ?? '');
  const [sortKey, setSortKey] = useState<SortKey>('date');
  const [browseOpen, setBrowseOpen] = useState(false);
  const [driveConnected, setDriveConnected] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const browseMenuRef = useRef<HTMLDivElement>(null);

  const loadDocuments = useCallback(async (search?: string) => {
    try {
      const response = await api.getDocuments(1, 100, search || undefined);
      setDocuments(response.documents);
      return response.documents;
    } catch {
      setError('Failed to load documents');
      return [];
    } finally {
      setLoading(false);
    }
  }, []);

  // Check Drive connection once on mount (best-effort — don't block the page)
  useEffect(() => {
    api.checkDriveConnected()
      .then(({ connected }) => setDriveConnected(connected))
      .catch(() => {/* not connected or network error — stay false */});
  }, []);

  useEffect(() => {
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
    loadDocuments(searchQuery).then((docs) => {
      const hasActive = docs.some(d => d.processingStatus === 'PENDING' || d.processingStatus === 'PROCESSING');
      if (hasActive) {
        pollRef.current = setInterval(async () => {
          const updated = await loadDocuments(searchQuery);
          const stillActive = updated.some(d => d.processingStatus === 'PENDING' || d.processingStatus === 'PROCESSING');
          if (!stillActive && pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
        }, 3000);
      }
    });
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [loadDocuments, searchQuery]);

  const MAX_FILE_SIZE = 50 * 1024 * 1024;

  const handleFileUpload = async (file: File) => {
    if (file.size > MAX_FILE_SIZE) { setError('File exceeds the 50 MB size limit.'); return; }
    setUploading(true);
    setError('');
    try {
      await api.uploadDocument(file, file.name.replace(/\.[^/.]+$/, ''));
      await loadDocuments(searchQuery);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setError(e.response?.data?.detail || 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault(); e.stopPropagation();
    setDragActive(e.type === 'dragenter' || e.type === 'dragover');
  };
  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault(); e.stopPropagation(); setDragActive(false);
    if (e.dataTransfer.files?.[0]) handleFileUpload(e.dataTransfer.files[0]);
  };
  const handleFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) handleFileUpload(e.target.files[0]);
  };

  // Close browse dropdown on outside click
  useEffect(() => {
    if (!browseOpen) return;
    const handler = (e: MouseEvent) => {
      if (browseMenuRef.current && !browseMenuRef.current.contains(e.target as Node)) {
        setBrowseOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, [browseOpen]);

  const handleFromDevice = () => {
    setBrowseOpen(false);
    fileInputRef.current?.click();
  };

  const handleFromDrive = () => {
    setBrowseOpen(false);
    navigate('/drive');
  };

  const handleDelete = async (documentId: string) => {
    if (!confirm('Delete this document?')) return;
    try { await api.deleteDocument(documentId); await loadDocuments(searchQuery); }
    catch { setError('Failed to delete document'); }
  };

  const handleRetry = async (documentId: string) => {
    setRetrying(documentId);
    setError('');
    try {
      await api.reprocessDocument(documentId);
      if (!pollRef.current) {
        pollRef.current = setInterval(async () => {
          const updated = await loadDocuments(searchQuery);
          const stillActive = updated.some(d => d.processingStatus === 'PENDING' || d.processingStatus === 'PROCESSING');
          if (!stillActive && pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
        }, 3000);
      }
      await loadDocuments(searchQuery);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setError(e.response?.data?.detail || 'Failed to reprocess document');
    } finally {
      setRetrying(null);
    }
  };

  const sorted = [...documents].sort((a, b) => {
    switch (sortKey) {
      case 'name': return a.title.localeCompare(b.title);
      case 'size': return b.fileSize - a.fileSize;
      case 'type': return a.fileType.localeCompare(b.fileType);
      default:     return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
    }
  });

  return (
    <Layout>
      {/* Header */}
      <div className="mb-8 flex items-center justify-between gap-4 flex-wrap">
        <div>
          <p className="page-eyebrow">Your files</p>
          <h1 className="page-title">Library</h1>
        </div>
        <div className="flex items-center gap-2 text-sm text-on-surface-variant">
          {!loading && (
            <span>{documents.length} file{documents.length !== 1 ? 's' : ''}</span>
          )}
        </div>
      </div>

      {/* Upload drop zone */}
      <div
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
        className="mb-6 border-2 border-dashed transition-all duration-150"
        style={{
          borderRadius: 3,
          backgroundColor: dragActive ? 'rgba(26,58,92,0.05)' : '#f5f3e8',
          borderColor: dragActive ? '#1a3a5c' : '#d4cdb8',
          transform: dragActive ? 'scale(1.005)' : undefined,
        }}
      >
        {/* Hidden file input — always mounted so programmatic .click() works */}
        <input
          ref={fileInputRef}
          id="file-upload"
          name="file-upload"
          type="file"
          className="hidden"
          onChange={handleFileInput}
          accept=".pdf,.png,.jpg,.jpeg,.mp3,.wav,.txt,.docx"
          disabled={uploading}
        />
        <div className="flex items-center gap-4 px-6 py-5">
          <div className="w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0 transition-colors" style={{ backgroundColor: dragActive ? '#1a3a5c' : 'rgba(26,58,92,0.1)', color: dragActive ? '#ffffff' : '#1a3a5c' }}>
            {uploading ? (
              <span className="material-symbols-outlined text-[22px] animate-spin">progress_activity</span>
            ) : (
              <span className="material-symbols-outlined text-[22px]">upload_file</span>
            )}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-semibold text-on-surface">
              {uploading ? 'Uploading…' : dragActive ? 'Drop to upload' : 'Upload a file'}
            </p>
            <p className="text-xs text-on-surface-variant mt-0.5">
              PDF, DOCX, TXT, PNG, JPG, MP3, WAV — up to 50 MB
            </p>
          </div>
          {!uploading && (
            <div className="relative flex-shrink-0" ref={browseMenuRef}>
              <button
                type="button"
                onClick={() => setBrowseOpen(v => !v)}
                className="flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors sticky-wiggle"
                style={{ backgroundColor: '#fef08a', color: '#1c1410', boxShadow: '2px 3px 0 rgba(0,0,0,0.12)', fontFamily: "'Patrick Hand', cursive" }}
              >
                Browse
                <span className="material-symbols-outlined text-[14px]">
                  {browseOpen ? 'expand_less' : 'expand_more'}
                </span>
              </button>
              {browseOpen && (
                <div className="absolute right-0 top-full mt-1.5 w-44 rounded-xl shadow-lg overflow-hidden z-20" style={{ backgroundColor: '#f5f3e8', border: '1px solid #d4cdb8' }}>
                  <button
                    type="button"
                    onClick={handleFromDevice}
                    className="flex items-center gap-2.5 w-full px-3.5 py-2.5 text-sm text-on-surface hover:bg-surface-container transition-colors"
                  >
                    <span className="material-symbols-outlined text-[17px] text-on-surface-variant">computer</span>
                    From device
                  </button>
                  <button
                    type="button"
                    onClick={handleFromDrive}
                    className="flex items-center gap-2.5 w-full px-3.5 py-2.5 text-sm text-on-surface hover:bg-surface-container transition-colors border-t border-outline-variant"
                  >
                    <span className="material-symbols-outlined text-[17px] text-on-surface-variant">add_to_drive</span>
                    Google Drive
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="mb-5 flex items-center gap-2.5 text-sm text-error bg-error-container/20 border border-error/15 rounded-xl px-4 py-3">
          <span className="material-symbols-outlined text-[17px] flex-shrink-0">error</span>
          {error}
        </div>
      )}

      {/* Toolbar */}
      <div className="flex items-center justify-between mb-5 gap-3">
        {/* Left: active filter chips */}
        <div className="flex items-center gap-2">
          {searchQuery && (
            <button
              onClick={() => setSearchQuery('')}
              className="flex items-center gap-1.5 text-xs font-semibold text-primary bg-primary/10 px-3 py-1.5 rounded-full"
            >
              <span className="material-symbols-outlined text-[13px]">filter_alt</span>
              &ldquo;{searchQuery}&rdquo;
              <span className="material-symbols-outlined text-[13px]">close</span>
            </button>
          )}
        </div>

        <div className="flex items-center gap-2">
          {/* Search */}
          <div className="relative">
            <span className="absolute inset-y-0 left-0 flex items-center pl-3 pointer-events-none">
              <span className="material-symbols-outlined text-[15px] text-on-surface-variant">search</span>
            </span>
            <input
              id="documents-search"
              name="documents-search"
              type="search"
              placeholder="Filter files…"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              className="pl-9 pr-3 py-2 h-8 rounded-lg text-sm focus:outline-none transition-all w-44"
              style={{ backgroundColor: '#faf9f0', border: '1px solid #8a7f6e', color: '#1c1410', fontFamily: "'Patrick Hand', cursive" }}
            />
          </div>

          {/* Sort */}
          <div className="flex items-center gap-0.5 rounded-lg p-1" style={{ backgroundColor: '#f5f3e8', border: '1px solid #d4cdb8' }}>
            {SORT_OPTIONS.map(({ key, icon, label }) => (
              <button
                key={key}
                onClick={() => setSortKey(key)}
                title={label}
                className="flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium transition-all"
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  backgroundColor: sortKey === key ? '#faf9f0' : 'transparent',
                  color: sortKey === key ? '#1a3a5c' : '#3d2c22',
                  boxShadow: sortKey === key ? '0 1px 3px rgba(0,0,0,0.1)' : 'none',
                }}
              >
                <span className="material-symbols-outlined text-[15px]">{icon}</span>
                <span className="hidden sm:inline">{label}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Grid */}
      {loading ? (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
          {[...Array(12)].map((_, i) => (
            <div key={i} className="skeleton h-48" style={{ borderRadius: 3 }} />
          ))}
        </div>
      ) : sorted.length === 0 ? (
        <div className="text-center py-24">
          <div className="w-16 h-16 rounded-2xl flex items-center justify-center mx-auto mb-4" style={{ backgroundColor: '#e5e0cc' }}>
            <span className="material-symbols-outlined text-3xl" style={{ color: '#8a7f6e' }}>folder_open</span>
          </div>
          <p className="font-semibold retro-label">
            {searchQuery ? `No files match "${searchQuery}"` : 'No files yet'}
          </p>
          {!searchQuery && (
            <p className="text-sm text-on-surface-variant/60 mt-1">
              Upload a document above to get started.
            </p>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
          {sorted.map(doc => (
            <FileCard
              key={doc.documentId}
              doc={doc}
              retrying={retrying}
              driveConnected={driveConnected}
              onDelete={handleDelete}
              onRetry={handleRetry}
            />
          ))}
        </div>
      )}
    </Layout>
  );
};
