import { useEffect, useRef, useState } from 'react';
import { useParams, useSearchParams, useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import { Layout } from '../components/Layout';

interface ChunkItem {
  chunkId: string;
  content: string;
  chunkIndex: number;
}

export const DocumentView = () => {
  const { documentId } = useParams<{ documentId: string }>();
  const [searchParams] = useSearchParams();
  const targetChunkId = searchParams.get('chunkId');
  const navigate = useNavigate();

  const [title, setTitle] = useState('');
  const [chunks, setChunks] = useState<ChunkItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const chunkRefs = useRef<Record<string, HTMLDivElement | null>>({});

  useEffect(() => {
    if (!documentId) return;
    api.getDocumentChunks(documentId)
      .then((data) => {
        setTitle(data.documentTitle);
        setChunks(data.chunks);
      })
      .catch(() => setError('Failed to load document'))
      .finally(() => setLoading(false));
  }, [documentId]);

  // Scroll to target chunk once chunks are loaded
  useEffect(() => {
    if (!targetChunkId || !chunks.length) return;
    const el = chunkRefs.current[targetChunkId];
    if (el) {
      setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'center' }), 100);
    }
  }, [chunks, targetChunkId]);

  return (
    <Layout>
      <div className="max-w-3xl mx-auto">
        <button
          onClick={() => navigate('/documents')}
          className="flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800 mb-6 transition-colors"
        >
          <span>←</span> Back to Documents
        </button>

        {loading && <p className="text-gray-400 text-sm">Loading document…</p>}
        {error && <p className="text-red-500 text-sm">{error}</p>}

        {!loading && !error && (
          <>
            <h1 className="text-2xl font-bold text-gray-900 mb-6">{title}</h1>
            <div className="space-y-3">
              {chunks.map((chunk) => {
                const isTarget = chunk.chunkId === targetChunkId;
                return (
                  <div
                    key={chunk.chunkId}
                    ref={(el) => { chunkRefs.current[chunk.chunkId] = el; }}
                    className={`rounded-lg px-4 py-3 text-sm leading-relaxed transition-colors ${
                      isTarget
                        ? 'bg-yellow-50 border-2 border-yellow-400 text-gray-800'
                        : 'bg-white border border-gray-100 text-gray-700'
                    }`}
                  >
                    {isTarget && (
                      <p className="text-xs font-semibold text-yellow-600 mb-1 uppercase tracking-wide">
                        Referenced passage
                      </p>
                    )}
                    <p>{chunk.content}</p>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>
    </Layout>
  );
};
