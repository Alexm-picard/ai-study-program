import { useState, useEffect } from 'react';
import { api } from '../lib/api';
import type { DriveFile } from '../types';
import { Layout } from '../components/Layout';

function getFileIcon(mimeType: string): string {
  if (mimeType.includes('pdf')) return 'picture_as_pdf';
  if (mimeType.includes('image')) return 'image';
  if (mimeType.includes('audio')) return 'audio_file';
  if (mimeType.includes('text') || mimeType.includes('document')) return 'article';
  return 'attach_file';
}

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return Math.round((bytes / Math.pow(k, i)) * 100) / 100 + ' ' + sizes[i];
}

export const GoogleDrive = () => {
  const [files, setFiles] = useState<DriveFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [importing, setImporting] = useState<Set<string>>(new Set());
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get('code');
    if (code) {
      loadFiles();
      window.history.replaceState({}, '', '/drive');
    }
  }, []);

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

  const loadFiles = async () => {
    setLoading(true);
    setError('');
    try {
      const response = await api.listGoogleDriveFiles();
      setFiles(response.files);
      setConnected(true);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setError(e.response?.data?.detail || 'Failed to load files');
      setConnected(false);
    } finally {
      setLoading(false);
    }
  };

  const handleImport = async (fileId: string) => {
    setImporting(prev => new Set([...prev, fileId]));
    setError('');
    try {
      await api.importGoogleDriveFile(fileId);
      alert('File import started! Check the Documents page for status.');
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setError(e.response?.data?.detail || 'Import failed');
    } finally {
      setImporting(prev => {
        const next = new Set(prev);
        next.delete(fileId);
        return next;
      });
    }
  };

  return (
    <Layout>
      <div className="max-w-3xl mx-auto">

        {/* Header */}
        <div className="mb-8 flex items-center justify-between gap-4 flex-wrap">
          <div>
            <p className="page-eyebrow">Integrations</p>
            <h1 className="page-title">Google Drive</h1>
          </div>
          {connected && (
            <button
              onClick={loadFiles}
              disabled={loading}
              className="btn btn-secondary btn-md"
            >
              <span className="material-symbols-outlined text-[17px]">refresh</span>
              {loading ? 'Refreshing…' : 'Refresh'}
            </button>
          )}
        </div>

        {/* Error */}
        {error && (
          <div className="mb-5 flex items-center gap-2.5 text-sm text-error bg-error-container/20 border border-error/15 rounded-xl px-4 py-3">
            <span className="material-symbols-outlined text-[17px] flex-shrink-0">error</span>
            {error}
          </div>
        )}

        {/* Not connected */}
        {!connected ? (
          <div className="bg-surface-container-low border border-outline-variant rounded-2xl p-12 text-center">
            <div className="w-16 h-16 rounded-2xl bg-surface-container-high flex items-center justify-center mx-auto mb-5">
              <span className="material-symbols-outlined text-on-surface-variant text-3xl">cloud_queue</span>
            </div>
            <h2 className="text-xl font-bold text-on-surface mb-2">Connect Google Drive</h2>
            <p className="text-sm text-on-surface-variant mb-8 max-w-sm mx-auto leading-relaxed">
              Import study materials directly from your Google Drive. PDFs, documents, and more.
            </p>
            <button
              onClick={handleConnect}
              className="btn btn-primary btn-lg inline-flex"
            >
              <svg className="w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12.545,10.239v3.821h5.445c-0.712,2.315-2.647,3.972-5.445,3.972c-3.332,0-6.033-2.701-6.033-6.032s2.701-6.032,6.033-6.032c1.498,0,2.866,0.549,3.921,1.453l2.814-2.814C17.503,2.988,15.139,2,12.545,2C7.021,2,2.543,6.477,2.543,12s4.478,10,10.002,10c8.396,0,10.249-7.85,9.426-11.748L12.545,10.239z"/>
              </svg>
              Connect Google Drive
            </button>
          </div>
        ) : loading ? (
          <div className="flex flex-col items-center justify-center py-20">
            <div className="spinner w-8 h-8 mb-4" />
            <p className="text-sm text-on-surface-variant">Loading files…</p>
          </div>
        ) : files.length === 0 ? (
          <div className="text-center py-16">
            <span className="material-symbols-outlined text-4xl text-on-surface-variant/30 block mb-3">folder_open</span>
            <p className="text-sm text-on-surface-variant">No files found in your Google Drive.</p>
          </div>
        ) : (
          <div className="bg-surface-container-low border border-outline-variant rounded-2xl overflow-hidden">
            <div className="divide-y divide-outline-variant">
              {files.map((file) => {
                const icon = getFileIcon(file.mimeType);
                const isImporting = importing.has(file.fileId);
                return (
                  <div key={file.fileId} className="flex items-center gap-4 px-5 py-4 hover:bg-surface-container transition-colors">
                    <div className="w-9 h-9 rounded-xl bg-surface-container-high flex items-center justify-center flex-shrink-0">
                      <span className="material-symbols-outlined text-on-surface-variant text-[18px]">{icon}</span>
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-semibold text-on-surface truncate">{file.name}</p>
                      <p className="text-xs text-on-surface-variant mt-0.5">
                        {formatBytes(file.size)} &middot; {new Date(file.modifiedTime).toLocaleDateString()}
                      </p>
                    </div>
                    <button
                      onClick={() => handleImport(file.fileId)}
                      disabled={isImporting}
                      className="btn btn-primary btn-sm flex-shrink-0"
                    >
                      {isImporting ? (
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
                );
              })}
            </div>
          </div>
        )}
      </div>
    </Layout>
  );
};
