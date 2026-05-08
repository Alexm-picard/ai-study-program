import { useState, useRef, useCallback, useEffect, useMemo } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useWindowVirtualizer } from '@tanstack/react-virtual';
import { Layout } from '../components/Layout';
import { api } from '../lib/api';
import { apiErrorMessage } from '../lib/apiError';
import { uploadDocumentSchema } from '../lib/validation';
import type { Document } from '../types/index';
import type { SortKey } from '../features/documents/index';
import { FileCard, SORT_OPTIONS } from '../features/documents/index';

// Approximate FileCard height including the gap. Used by the virtualizer
// to decide how many rows fit in the viewport. Off by a few pixels is
// fine — react-virtual's overscan covers the discrepancy.
const ROW_HEIGHT_PX = 220;
const VIRTUALIZE_THRESHOLD = 30; // skip the virtualizer overhead for small libraries

export const Documents = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [uploading, setUploading] = useState(false);
  const [retrying, setRetrying] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [dragActive, setDragActive] = useState(false);
  const [searchQuery, setSearchQuery] = useState(() => searchParams.get('q') ?? '');
  const [sortKey, setSortKey] = useState<SortKey>('date');
  const [browseOpen, setBrowseOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const browseMenuRef = useRef<HTMLDivElement>(null);

  // ── Documents query with dynamic polling ────────────────────────────────
  const { data: documentsData, isLoading: loading } = useQuery({
    queryKey: ['documents', 'list', searchQuery],
    queryFn: () => api.getDocuments(1, 100, searchQuery || undefined),
    // Poll every 3 s while any document is still processing
    refetchInterval: (query) => {
      const docs = query.state.data?.documents ?? [];
      const hasActive = docs.some(
        (d: Document) => d.processingStatus === 'PENDING' || d.processingStatus === 'PROCESSING',
      );
      return hasActive ? 3000 : false;
    },
  });

  const documents: Document[] = documentsData?.documents ?? [];

  // ── Drive connection check (best-effort, non-blocking) ───────────────────
  const { data: driveData } = useQuery({
    queryKey: ['drive', 'connected'],
    queryFn: () => api.checkDriveConnected(),
    // Don't retry on failure — it just means not connected
    retry: false,
    // Not critical to re-check often
    staleTime: 60_000,
  });
  const driveConnected = driveData?.connected ?? false;

  // ── Upload mutation ──────────────────────────────────────────────────────
  const uploadMutation = useMutation({
    mutationFn: ({ file }: { file: File }) =>
      api.uploadDocument(file, file.name.replace(/\.[^/.]+$/, '')),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'list'] });
    },
    onError: (err: unknown) => {
      setError(apiErrorMessage(err, 'Upload failed'));
    },
  });

  // ── Delete mutation ──────────────────────────────────────────────────────
  const deleteMutation = useMutation({
    mutationFn: (documentId: string) => api.deleteDocument(documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'list'] });
    },
    onError: () => {
      setError('Failed to delete document');
    },
  });

  // ── Reprocess mutation ───────────────────────────────────────────────────
  const reprocessMutation = useMutation({
    mutationFn: (documentId: string) => api.reprocessDocument(documentId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['documents', 'list'] });
    },
    onError: (err: unknown) => {
      setError(apiErrorMessage(err, 'Failed to reprocess document'));
    },
  });

  const handleFileUpload = async (file: File) => {
    const result = uploadDocumentSchema.safeParse({ file });
    if (!result.success) {
      setError(result.error.issues[0]?.message ?? 'Invalid file');
      return;
    }
    setUploading(true);
    setError('');
    try {
      await uploadMutation.mutateAsync({ file });
    } finally {
      setUploading(false);
    }
  };

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(e.type === 'dragenter' || e.type === 'dragover');
  };
  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files?.[0]) void handleFileUpload(e.dataTransfer.files[0]);
  };
  const handleFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) void handleFileUpload(e.target.files[0]);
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
    setError('');
    await deleteMutation.mutateAsync(documentId);
  };

  const handleRetry = useCallback(
    async (documentId: string) => {
      setRetrying(documentId);
      setError('');
      try {
        await reprocessMutation.mutateAsync(documentId);
      } finally {
        setRetrying(null);
      }
    },
    [reprocessMutation],
  );

  const sorted = [...documents].sort((a, b) => {
    switch (sortKey) {
      case 'name':
        return a.title.localeCompare(b.title);
      case 'size':
        return b.fileSize - a.fileSize;
      case 'type':
        return a.fileType.localeCompare(b.fileType);
      default:
        return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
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
            <span>
              {documents.length} file{documents.length !== 1 ? 's' : ''}
            </span>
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
          backgroundColor: dragActive ? 'rgba(26,58,92,0.05)' : 'var(--retro-paper-dark)',
          borderColor: dragActive ? 'var(--retro-navy)' : 'var(--retro-tan)',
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
          <div
            className="w-11 h-11 rounded-xl flex items-center justify-center flex-shrink-0 transition-colors"
            style={{
              backgroundColor: dragActive ? 'var(--retro-navy)' : 'rgba(26,58,92,0.1)',
              color: dragActive ? '#ffffff' : 'var(--retro-navy)',
            }}
          >
            {uploading ? (
              <span className="material-symbols-outlined text-[22px] animate-spin">
                progress_activity
              </span>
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
                onClick={() => setBrowseOpen((v) => !v)}
                className="flex items-center gap-1 text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors sticky-wiggle"
                style={{
                  backgroundColor: 'var(--retro-sticky-yellow)',
                  color: 'var(--retro-on-sticky-yellow)',
                  boxShadow: '2px 3px 0 rgba(0,0,0,0.12)',
                  fontFamily: "'Patrick Hand', cursive",
                }}
              >
                Browse
                <span className="material-symbols-outlined text-[14px]">
                  {browseOpen ? 'expand_less' : 'expand_more'}
                </span>
              </button>
              {browseOpen && (
                <div
                  className="absolute right-0 top-full mt-1.5 w-44 rounded-xl shadow-lg overflow-hidden z-20"
                  style={{
                    backgroundColor: 'var(--retro-paper-dark)',
                    border: '1px solid #d4cdb8',
                  }}
                >
                  <button
                    type="button"
                    onClick={handleFromDevice}
                    className="flex items-center gap-2.5 w-full px-3.5 py-2.5 text-sm text-on-surface hover:bg-surface-container transition-colors"
                  >
                    <span className="material-symbols-outlined text-[17px] text-on-surface-variant">
                      computer
                    </span>
                    From device
                  </button>
                  <button
                    type="button"
                    onClick={handleFromDrive}
                    className="flex items-center gap-2.5 w-full px-3.5 py-2.5 text-sm text-on-surface hover:bg-surface-container transition-colors border-t border-outline-variant"
                  >
                    <span className="material-symbols-outlined text-[17px] text-on-surface-variant">
                      add_to_drive
                    </span>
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
              <span className="material-symbols-outlined text-[15px] text-on-surface-variant">
                search
              </span>
            </span>
            <input
              id="documents-search"
              name="documents-search"
              type="search"
              placeholder="Filter files…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-9 pr-3 py-2 h-8 rounded-lg text-sm focus:outline-none transition-all w-44"
              style={{
                backgroundColor: 'var(--retro-cream)',
                border: '1px solid #8a7f6e',
                color: 'var(--retro-ink)',
                fontFamily: "'Patrick Hand', cursive",
              }}
            />
          </div>

          {/* Sort */}
          <div
            className="flex items-center gap-0.5 rounded-lg p-1"
            style={{ backgroundColor: 'var(--retro-paper-dark)', border: '1px solid #d4cdb8' }}
          >
            {SORT_OPTIONS.map(({ key, icon, label }) => (
              <button
                key={key}
                onClick={() => setSortKey(key)}
                title={label}
                className="flex items-center gap-1 px-2 py-1 rounded-md text-xs font-medium transition-all"
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  backgroundColor: sortKey === key ? 'var(--retro-cream)' : 'transparent',
                  color: sortKey === key ? 'var(--retro-navy)' : 'var(--retro-ink-light)',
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
          <div
            className="w-16 h-16 rounded-2xl flex items-center justify-center mx-auto mb-4"
            style={{ backgroundColor: '#e5e0cc' }}
          >
            <span
              className="material-symbols-outlined text-3xl"
              style={{ color: 'var(--retro-muted)' }}
            >
              folder_open
            </span>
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
      ) : sorted.length < VIRTUALIZE_THRESHOLD ? (
        // Small libraries — direct render. Virtualizing < 30 cards just
        // adds layout complexity for no measurable win.
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4">
          {sorted.map((doc) => (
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
      ) : (
        <VirtualizedDocumentGrid
          documents={sorted}
          retrying={retrying}
          driveConnected={driveConnected}
          onDelete={handleDelete}
          onRetry={handleRetry}
        />
      )}
    </Layout>
  );
};

// Row-based window virtualizer for the documents grid. Renders only the
// rows currently in viewport (plus a small overscan), keeping DOM size
// bounded regardless of library size. Approximates row height at
// ROW_HEIGHT_PX; off-by-a-few-pixels is fine — react-virtual's overscan
// (5 rows by default) covers measurement drift.
function VirtualizedDocumentGrid({
  documents,
  retrying,
  driveConnected,
  onDelete,
  onRetry,
}: {
  documents: Document[];
  retrying: string | null;
  driveConnected: boolean;
  onDelete: (id: string) => void;
  onRetry: (id: string) => void;
}) {
  // Detect column count from the same Tailwind breakpoints the
  // non-virtualized grid uses. Re-compute on resize.
  const [cols, setCols] = useState(() => columnsForViewport());
  useEffect(() => {
    const onResize = () => setCols(columnsForViewport());
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  // Chunk the flat list into rows of N columns.
  const rows = useMemo(() => {
    const out: Document[][] = [];
    for (let i = 0; i < documents.length; i += cols) {
      out.push(documents.slice(i, i + cols));
    }
    return out;
  }, [documents, cols]);

  const virtualizer = useWindowVirtualizer({
    count: rows.length,
    estimateSize: () => ROW_HEIGHT_PX,
    overscan: 5,
  });

  const items = virtualizer.getVirtualItems();
  const totalSize = virtualizer.getTotalSize();
  const offsetTop = items[0]?.start ?? 0;

  return (
    <div style={{ height: totalSize, position: 'relative', width: '100%' }}>
      <div style={{ transform: `translateY(${offsetTop}px)` }}>
        {items.map((virtualRow) => {
          const rowDocs = rows[virtualRow.index] ?? [];
          return (
            <div
              key={virtualRow.key}
              data-index={virtualRow.index}
              ref={virtualizer.measureElement}
              className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4 pb-4"
            >
              {rowDocs.map((doc) => (
                <FileCard
                  key={doc.documentId}
                  doc={doc}
                  retrying={retrying}
                  driveConnected={driveConnected}
                  onDelete={onDelete}
                  onRetry={onRetry}
                />
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/**
 * Match the Tailwind breakpoints used by the grid above:
 *   default → 2 cols
 *   sm (640px) → 3
 *   md (768px) → 4
 *   lg (1024px) → 5
 *   xl (1280px) → 6
 */
function columnsForViewport(): number {
  if (typeof window === 'undefined') return 5;
  const w = window.innerWidth;
  if (w >= 1280) return 6;
  if (w >= 1024) return 5;
  if (w >= 768) return 4;
  if (w >= 640) return 3;
  return 2;
}
