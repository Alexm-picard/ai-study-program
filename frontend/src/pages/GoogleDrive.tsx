import { useState, useEffect } from 'react';
import { api } from '../lib/api';
import type { DriveFile } from '../types';
import { Layout } from '../components/Layout';

export const GoogleDrive = () => {
  const [files, setFiles] = useState<DriveFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [importing, setImporting] = useState<Set<string>>(new Set());
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    // Check if we have OAuth callback params
    const params = new URLSearchParams(window.location.search);
    const code = params.get('code');

    if (code) {
      // OAuth callback - load files
      loadFiles();
      // Clean up URL
      window.history.replaceState({}, '', '/drive');
    }
  }, []);

  const handleConnect = async () => {
    try {
      const response = await api.getGoogleDriveAuthUrl();
      // Validate the redirect URL is actually Google's OAuth endpoint
      const oauthUrl = new URL(response.authorizationUrl);
      if (oauthUrl.hostname !== 'accounts.google.com') {
        setError('Invalid OAuth URL received');
        return;
      }
      window.location.href = response.authorizationUrl;
    } catch (err: any) {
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
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to load files');
      setConnected(false);
    } finally {
      setLoading(false);
    }
  };

  const handleImport = async (fileId: string) => {
    setImporting(new Set(importing).add(fileId));
    setError('');

    try {
      await api.importGoogleDriveFile(fileId);
      alert('File import started! Check the Documents page for status.');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Import failed');
    } finally {
      const newImporting = new Set(importing);
      newImporting.delete(fileId);
      setImporting(newImporting);
    }
  };

  const formatBytes = (bytes: number) => {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
  };

  const getFileIcon = (mimeType: string) => {
    if (mimeType.includes('pdf')) return '📄';
    if (mimeType.includes('image')) return '🖼️';
    if (mimeType.includes('audio')) return '🎵';
    if (mimeType.includes('text') || mimeType.includes('document')) return '📝';
    return '📎';
  };

  return (
    <Layout>
      <div className="space-y-6">
        <div className="flex justify-between items-center">
          <h1 className="text-3xl font-bold text-gray-900">Google Drive Integration</h1>
          {connected && (
            <button
              onClick={loadFiles}
              disabled={loading}
              className="px-4 py-2 border border-gray-300 rounded-md shadow-sm text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 disabled:opacity-50"
            >
              {loading ? 'Refreshing...' : 'Refresh'}
            </button>
          )}
        </div>

        {error && (
          <div className="rounded-md bg-red-50 p-4">
            <p className="text-sm text-red-800">{error}</p>
          </div>
        )}

        {!connected ? (
          <div className="bg-white shadow rounded-lg p-8 text-center">
            <svg
              className="mx-auto h-16 w-16 text-gray-400 mb-4"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z"
              />
            </svg>
            <h2 className="text-xl font-semibold text-gray-900 mb-2">
              Connect to Google Drive
            </h2>
            <p className="text-gray-600 mb-6">
              Import your study materials directly from Google Drive
            </p>
            <button
              onClick={handleConnect}
              className="inline-flex items-center px-6 py-3 border border-transparent text-base font-medium rounded-md shadow-sm text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
            >
              <svg className="w-5 h-5 mr-2" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12.545,10.239v3.821h5.445c-0.712,2.315-2.647,3.972-5.445,3.972c-3.332,0-6.033-2.701-6.033-6.032s2.701-6.032,6.033-6.032c1.498,0,2.866,0.549,3.921,1.453l2.814-2.814C17.503,2.988,15.139,2,12.545,2C7.021,2,2.543,6.477,2.543,12s4.478,10,10.002,10c8.396,0,10.249-7.85,9.426-11.748L12.545,10.239z"/>
              </svg>
              Connect Google Drive
            </button>
          </div>
        ) : loading ? (
          <div className="text-center py-8">Loading files...</div>
        ) : files.length === 0 ? (
          <div className="text-center py-8 text-gray-500">
            No files found in your Google Drive
          </div>
        ) : (
          <div className="bg-white shadow overflow-hidden sm:rounded-md">
            <ul className="divide-y divide-gray-200">
              {files.map((file) => (
                <li key={file.fileId}>
                  <div className="px-4 py-4 sm:px-6 hover:bg-gray-50">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center flex-1 min-w-0">
                        <span className="text-2xl mr-3">{getFileIcon(file.mimeType)}</span>
                        <div className="flex-1 min-w-0">
                          <p className="text-sm font-medium text-gray-900 truncate">
                            {file.name}
                          </p>
                          <div className="mt-1 flex items-center space-x-4 text-sm text-gray-500">
                            <span>{formatBytes(file.size)}</span>
                            <span>{new Date(file.modifiedTime).toLocaleDateString()}</span>
                          </div>
                        </div>
                      </div>
                      <button
                        onClick={() => handleImport(file.fileId)}
                        disabled={importing.has(file.fileId)}
                        className="ml-4 px-4 py-2 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 disabled:opacity-50"
                      >
                        {importing.has(file.fileId) ? 'Importing...' : 'Import'}
                      </button>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Layout>
  );
};
