import { useState, useEffect, useRef } from 'react';
import { api } from '../lib/api';
import { apiError, apiErrorMessage } from '../lib/apiError';
import type { DriveFile } from '../types';
import { Layout } from '../components/Layout';
import type { SortKey } from '../features/google-drive/index';
import { graphCardStyle, SORT_OPTIONS, DriveCard } from '../features/google-drive/index';

// ── Page ──────────────────────────────────────────────────────────────────────

export const GoogleDrive = () => {
  const [files, setFiles] = useState<DriveFile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [importSuccess, setImportSuccess] = useState<string | null>(null);
  const [importing, setImporting] = useState<Set<string>>(new Set());
  const [imported, setImported] = useState<Set<string>>(new Set());
  const [connected, setConnected] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('name');
  const didInit = useRef(false);

  const loadFiles = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await api.listGoogleDriveFiles();
      setFiles(response.files);
      setConnected(true);
    } catch (err: unknown) {
      const { status, message } = apiError(err, 'Failed to load files');
      if (status === 401) {
        setConnected(false);
      } else {
        setError(message);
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
    setImporting((prev) => new Set([...prev, fileId]));
    setError('');
    setImportSuccess(null);
    try {
      const result = await api.importGoogleDriveFile(fileId);
      if (result.success) {
        setImported((prev) => new Set([...prev, fileId]));
        setImportSuccess(`"${fileName}" added to your library and queued for processing.`);
      } else {
        setError(result.message || 'Import failed');
      }
    } catch (err: unknown) {
      setError(apiErrorMessage(err, 'Import failed'));
    } finally {
      setImporting((prev) => {
        const n = new Set(prev);
        n.delete(fileId);
        return n;
      });
    }
  };

  const filtered = files.filter(
    (f) => !searchQuery || f.name.toLowerCase().includes(searchQuery.toLowerCase()),
  );

  const sorted = [...filtered].sort((a, b) => {
    if (sortKey === 'size') return b.size - a.size;
    if (sortKey === 'date')
      return new Date(b.modifiedTime).getTime() - new Date(a.modifiedTime).getTime();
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
            <span>
              {files.length} file{files.length !== 1 ? 's' : ''}
            </span>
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
          <div
            className="w-16 h-16 rounded-2xl flex items-center justify-center mx-auto mb-5"
            style={{ backgroundColor: '#e5e0cc' }}
          >
            <span
              className="material-symbols-outlined text-3xl"
              style={{ color: 'var(--retro-muted)' }}
            >
              add_to_drive
            </span>
          </div>
          <h2 className="text-xl font-bold mb-2 retro-heading">Connect Google Drive</h2>
          <p className="text-sm mb-5 max-w-sm mx-auto leading-relaxed retro-label">
            Import study materials directly from your Google Drive. PDFs, documents, presentations,
            and more.
          </p>
          <div
            className="text-left rounded-lg px-4 py-3 mb-6 max-w-sm mx-auto space-y-2"
            style={{ backgroundColor: 'var(--retro-paper-darker)', border: '1px solid #d4cdb8' }}
          >
            <p className="text-xs font-semibold text-on-surface-variant uppercase tracking-wide">
              Permissions requested
            </p>
            <div className="flex items-start gap-2">
              <span className="material-symbols-outlined text-[15px] text-primary mt-0.5 flex-shrink-0">
                check_circle
              </span>
              <p className="text-xs text-on-surface-variant leading-relaxed">
                <strong className="text-on-surface">Read-only access</strong> to view and import
                files you choose. We never modify or delete your Drive files.
              </p>
            </div>
            <div className="flex items-start gap-2">
              <span className="material-symbols-outlined text-[15px] text-primary mt-0.5 flex-shrink-0">
                check_circle
              </span>
              <p className="text-xs text-on-surface-variant leading-relaxed">
                <strong className="text-on-surface">File metadata</strong> (names, types, sizes) to
                display your Drive files in the browser.
              </p>
            </div>
            <div className="flex items-start gap-2">
              <span className="material-symbols-outlined text-[15px] text-error mt-0.5 flex-shrink-0">
                cancel
              </span>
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
            <a
              href="/privacy"
              className="underline hover:text-on-surface-variant transition-colors"
            >
              Privacy Policy
            </a>
            .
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
                  <span
                    className="material-symbols-outlined text-[15px]"
                    style={{ color: 'var(--retro-muted)' }}
                  >
                    search
                  </span>
                </span>
                <input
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

              {/* Refresh */}
              <button onClick={loadFiles} className="btn btn-secondary btn-sm" title="Refresh">
                <span className="material-symbols-outlined text-[15px]">refresh</span>
              </button>
            </div>
          </div>

          {/* Empty state */}
          {sorted.length === 0 ? (
            <div className="text-center py-20">
              <span className="material-symbols-outlined text-4xl text-on-surface-variant/30 block mb-3">
                folder_open
              </span>
              <p className="text-sm text-on-surface-variant">
                {searchQuery
                  ? 'No files match your search.'
                  : 'No files found in your Google Drive.'}
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-4">
              {sorted.map((file) => (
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
