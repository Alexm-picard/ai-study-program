import { useState, useEffect, useRef } from 'react';
import { api } from '../lib/api';
import type { DriveFile } from '../types';
import { Layout } from '../components/Layout';
import type React from 'react';

// ── Retro style objects ────────────────────────────────────────────────────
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

// ── Helpers ───────────────────────────────────────────────────────────────

const FILE_META: Record<string, { icon: string; bg: string; text: string; label: string }> = {
  pdf:  { icon: 'picture_as_pdf', bg: 'bg-error-container',     text: 'text-error',                  label: 'PDF'  },
  docx: { icon: 'description',    bg: 'bg-primary-container',   text: 'text-on-primary-container',   label: 'DOCX' },
  doc:  { icon: 'description',    bg: 'bg-primary-container',   text: 'text-on-primary-container',   label: 'DOC'  },
  png:  { icon: 'image',          bg: 'bg-tertiary-container',  text: 'text-on-tertiary-container',  label: 'PNG'  },
  jpg:  { icon: 'image',          bg: 'bg-tertiary-container',  text: 'text-on-tertiary-container',  label: 'JPG'  },
  jpeg: { icon: 'image',          bg: 'bg-tertiary-container',  text: 'text-on-tertiary-container',  label: 'JPG'  },
  mp3:  { icon: 'audio_file',     bg: 'bg-secondary-container', text: 'text-on-secondary-container', label: 'MP3'  },
  wav:  { icon: 'audio_file',     bg: 'bg-secondary-container', text: 'text-on-secondary-container', label: 'WAV'  },
  txt:  { icon: 'article',        bg: 'bg-surface-container',   text: 'text-on-surface-variant',     label: 'TXT'  },
};

function getFileMeta(name: string, mimeType: string) {
  const ext = name.includes('.') ? name.split('.').pop()!.toLowerCase() : '';
  if (FILE_META[ext]) return { ...FILE_META[ext] };
  if (mimeType.includes('pdf'))        return FILE_META['pdf'];
  if (mimeType.includes('image'))      return FILE_META['png'];
  if (mimeType.includes('audio'))      return FILE_META['mp3'];
  if (mimeType.includes('document') || mimeType.includes('word')) return FILE_META['docx'];
  if (mimeType.includes('text'))       return FILE_META['txt'];
  // Google Workspace types
  if (mimeType.includes('google-apps.document'))     return { ...FILE_META['docx'], label: 'Doc' };
  if (mimeType.includes('google-apps.presentation')) return { ...FILE_META['pdf'],  label: 'Slides' };
  if (mimeType.includes('google-apps.spreadsheet'))  return { ...FILE_META['txt'],  label: 'Sheet' };
  return { icon: 'attach_file', bg: 'bg-surface-container', text: 'text-on-surface-variant', label: ext.toUpperCase() || 'FILE' };
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return '—';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return Math.round((bytes / Math.pow(k, i)) * 10) / 10 + ' ' + sizes[i];
}

type SortKey = 'name' | 'size' | 'date';

const SORT_OPTIONS: { key: SortKey; icon: string; label: string }[] = [
  { key: 'name', icon: 'sort_by_alpha', label: 'Name' },
  { key: 'size', icon: 'data_usage',    label: 'Size' },
  { key: 'date', icon: 'schedule',      label: 'Recent' },
];

// ── Thumbnail area ────────────────────────────────────────────────────────

function ThumbnailArea({
  file,
  meta,
  imported,
}: {
  file: DriveFile;
  meta: { icon: string; bg: string; text: string; label: string };
  imported: boolean;
}) {
  const [imgFailed, setImgFailed] = useState(false);
  const showIcon = !file.thumbnailLink || imgFailed;

  return (
    <div className={`${showIcon ? meta.bg : 'bg-surface-container'} flex items-center justify-center h-32 flex-shrink-0 relative overflow-hidden`}>
      {file.thumbnailLink && !imgFailed && (
        <img
          src={file.thumbnailLink.replace(/=s\d+$/, '=s400')}
          alt={file.name}
          className="w-full h-full object-cover"
          onError={() => setImgFailed(true)}
        />
      )}
      {showIcon && (
        <span
          className={`material-symbols-outlined text-5xl ${meta.text}`}
          style={{ fontVariationSettings: "'FILL' 1" }}
        >
          {meta.icon}
        </span>
      )}

      {/* File type badge */}
      <span className={`absolute bottom-2 left-2 text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded ${meta.bg} ${meta.text}`}>
        {meta.label}
      </span>

      {/* Imported badge */}
      {imported && (
        <span className="absolute top-2 right-2 chip-success text-[10px] font-bold uppercase tracking-tight px-2 py-0.5 rounded-full flex items-center gap-1">
          <span className="material-symbols-outlined text-[11px]">check_circle</span>
          Imported
        </span>
      )}
    </div>
  );
}

// ── Drive file card ───────────────────────────────────────────────────────

function DriveCard({
  file,
  importing,
  imported,
  onImport,
}: {
  file: DriveFile;
  importing: boolean;
  imported: boolean;
  onImport: (id: string, name: string) => void;
}) {
  const meta = getFileMeta(file.name, file.mimeType);

  return (
    <div className="group relative overflow-hidden flex flex-col transition-all duration-200 hover:shadow-md sticky-wiggle" style={graphCardStyle}>
      {/* Thumbnail area */}
      <ThumbnailArea file={file} meta={meta} imported={imported} />

      {/* Info */}
      <div className="p-3.5 flex flex-col gap-1.5 flex-1">
        <p className="text-sm font-semibold text-on-surface truncate leading-snug" title={file.name}>
          {file.name}
        </p>
        <div className="flex items-center justify-between mt-auto pt-1">
          <span className="text-xs text-on-surface-variant">{formatBytes(file.size)}</span>
          <span className="text-xs text-on-surface-variant">
            {new Date(file.modifiedTime).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
          </span>
        </div>
      </div>

      {/* Import button — appears on hover */}
      {!imported && (
        <div className="absolute inset-0 bg-surface/60 backdrop-blur-[2px] rounded-2xl flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
          <button
            onClick={() => onImport(file.fileId, file.name)}
            disabled={importing}
            className="btn btn-primary btn-sm shadow-lg"
          >
            {importing ? (
              <>
                <span className="material-symbols-outlined text-[14px] animate-spin">progress_activity</span>
                Importing…
              </>
            ) : (
              <>
                <span className="material-symbols-outlined text-[14px]">download</span>
                Import
              </>
            )}
          </button>
        </div>
      )}
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────

export const GoogleDrive = () => {
  const [files, setFiles]           = useState<DriveFile[]>([]);
  const [loading, setLoading]       = useState(true);
  const [error, setError]           = useState('');
  const [importSuccess, setImportSuccess] = useState<string | null>(null);
  const [importing, setImporting]   = useState<Set<string>>(new Set());
  const [imported, setImported]     = useState<Set<string>>(new Set());
  const [connected, setConnected]   = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortKey, setSortKey]       = useState<SortKey>('name');
  const didInit = useRef(false);

  const loadFiles = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await api.listGoogleDriveFiles();
      setFiles(response.files);
      setConnected(true);
    } catch (err: unknown) {
      const e = err as { response?: { status?: number; data?: { detail?: string } } };
      if (e.response?.status === 401) {
        setConnected(false);
      } else {
        setError(e.response?.data?.detail || 'Failed to load files');
        setConnected(false);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (didInit.current) return;
    didInit.current = true;
    const params = new URLSearchParams(window.location.search);
    if (params.get('connected') === '1') {
      window.history.replaceState({}, '', '/drive');
    }
    const err = params.get('error');
    if (err) {
      window.history.replaceState({}, '', '/drive');
      setError(`Google sign-in failed: ${err.replace(/_/g, ' ')}`);
      setLoading(false);
      return;
    }
    loadFiles();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const handleConnect = async () => {
    try {
      const response = await api.getGoogleDriveAuthUrl();
      const oauthUrl = new URL(response.authorizationUrl);
      if (oauthUrl.hostname !== 'accounts.google.com') {
        setError('Invalid OAuth URL received');
        return;
      }
      window.location.href = response.authorizationUrl;
    } catch {
      setError('Failed to connect to Google Drive');
    }
  };

  const handleImport = async (fileId: string, fileName: string) => {
    setImporting(prev => new Set([...prev, fileId]));
    setError('');
    setImportSuccess(null);
    try {
      const result = await api.importGoogleDriveFile(fileId);
      if (result.success) {
        setImported(prev => new Set([...prev, fileId]));
        setImportSuccess(`"${fileName}" added to your library and queued for processing.`);
      } else {
        setError(result.message || 'Import failed');
      }
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setError(e.response?.data?.detail || 'Import failed');
    } finally {
      setImporting(prev => { const n = new Set(prev); n.delete(fileId); return n; });
    }
  };

  const filtered = files.filter(f =>
    !searchQuery || f.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const sorted = [...filtered].sort((a, b) => {
    if (sortKey === 'size') return b.size - a.size;
    if (sortKey === 'date') return new Date(b.modifiedTime).getTime() - new Date(a.modifiedTime).getTime();
    return a.name.localeCompare(b.name);
  });

  return (
    <Layout>
      {/* Header */}
      <div className="mb-8 flex items-center justify-between gap-4 flex-wrap">
        <div>
          <p className="page-eyebrow">Integrations</p>
          <h1 className="page-title">Google Drive</h1>
        </div>
        <div className="flex items-center gap-2 text-sm text-on-surface-variant">
          {connected && !loading && (
            <span>{files.length} file{files.length !== 1 ? 's' : ''}</span>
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

      {/* Success */}
      {importSuccess && (
        <div className="mb-5 flex items-center gap-2.5 text-sm text-tertiary bg-tertiary-container/20 border border-tertiary/15 rounded-xl px-4 py-3">
          <span className="material-symbols-outlined text-[17px] flex-shrink-0">check_circle</span>
          {importSuccess}
        </div>
      )}

      {/* Loading spinner (initial) */}
      {loading ? (
        <div className="flex flex-col items-center justify-center py-24">
          <div className="spinner w-8 h-8 mb-4" />
          <p className="text-sm text-on-surface-variant">Loading Drive…</p>
        </div>

      ) : !connected ? (
        /* Not connected */
        <div className="p-12 text-center" style={graphCardStyle}>
          <div className="w-16 h-16 rounded-2xl flex items-center justify-center mx-auto mb-5" style={{ backgroundColor: '#e5e0cc' }}>
            <span className="material-symbols-outlined text-3xl" style={{ color: '#8a7f6e' }}>add_to_drive</span>
          </div>
          <h2 className="text-xl font-bold mb-2 retro-heading">Connect Google Drive</h2>
          <p className="text-sm mb-5 max-w-sm mx-auto leading-relaxed retro-label">
            Import study materials directly from your Google Drive. PDFs, documents, presentations, and more.
          </p>
          <div className="text-left rounded-lg px-4 py-3 mb-6 max-w-sm mx-auto space-y-2" style={{ backgroundColor: '#ede9d8', border: '1px solid #d4cdb8' }}>
            <p className="text-xs font-semibold text-on-surface-variant uppercase tracking-wide">Permissions requested</p>
            <div className="flex items-start gap-2">
              <span className="material-symbols-outlined text-[15px] text-primary mt-0.5 flex-shrink-0">check_circle</span>
              <p className="text-xs text-on-surface-variant leading-relaxed">
                <strong className="text-on-surface">Read-only access</strong> to view and import files you choose. We never modify or delete your Drive files.
              </p>
            </div>
            <div className="flex items-start gap-2">
              <span className="material-symbols-outlined text-[15px] text-primary mt-0.5 flex-shrink-0">check_circle</span>
              <p className="text-xs text-on-surface-variant leading-relaxed">
                <strong className="text-on-surface">File metadata</strong> (names, types, sizes) to display your Drive files in the browser.
              </p>
            </div>
            <div className="flex items-start gap-2">
              <span className="material-symbols-outlined text-[15px] text-error mt-0.5 flex-shrink-0">cancel</span>
              <p className="text-xs text-on-surface-variant leading-relaxed">
                No access to Gmail, Contacts, Calendar, or any other Google services.
              </p>
            </div>
          </div>
          <button onClick={handleConnect} className="btn btn-primary btn-lg inline-flex">
            <span className="material-symbols-outlined text-[17px]">add_to_drive</span>
            Connect Google Drive
          </button>
          <p className="text-xs text-on-surface-variant/60 mt-4 max-w-xs mx-auto">
            You can disconnect at any time from Settings. By connecting, you agree to our{' '}
            <a href="/privacy" className="underline hover:text-on-surface-variant transition-colors">Privacy Policy</a>.
          </p>
        </div>

      ) : (
        <>
          {/* Toolbar */}
          <div className="flex items-center justify-between mb-5 gap-3">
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
                  <span className="material-symbols-outlined text-[15px]" style={{ color: '#8a7f6e' }}>search</span>
                </span>
                <input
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

              {/* Refresh */}
              <button
                onClick={loadFiles}
                className="btn btn-secondary btn-sm"
                title="Refresh"
              >
                <span className="material-symbols-outlined text-[15px]">refresh</span>
              </button>
            </div>
          </div>

          {/* Empty state */}
          {sorted.length === 0 ? (
            <div className="text-center py-20">
              <span className="material-symbols-outlined text-4xl text-on-surface-variant/30 block mb-3">folder_open</span>
              <p className="text-sm text-on-surface-variant">
                {searchQuery ? 'No files match your search.' : 'No files found in your Google Drive.'}
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4">
              {sorted.map(file => (
                <DriveCard
                  key={file.fileId}
                  file={file}
                  importing={importing.has(file.fileId)}
                  imported={imported.has(file.fileId)}
                  onImport={handleImport}
                />
              ))}
            </div>
          )}
        </>
      )}
    </Layout>
  );
};
