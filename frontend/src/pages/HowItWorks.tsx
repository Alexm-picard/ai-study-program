import { Layout } from '../components/Layout';
import {
  card,
  sectionCard,
  mono,
  badge,
  RagDiagram,
  Sm2Diagram,
  PipelineDiagram,
} from '../features/how-it-works/index';

// ── Main page ─────────────────────────────────────────────────────────────────

export const HowItWorks = () => {
  return (
    <Layout>
      <div className="max-w-4xl mx-auto space-y-8 pb-16">
        {/* Header */}
        <div>
          <h1
            className="text-3xl font-bold mb-2"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-ink)' }}
          >
            How StudyForesight Works
          </h1>
          <p className="text-sm leading-relaxed" style={{ color: '#5c4a3a' }}>
            A technical overview of the engineering decisions behind the platform. Built for
            interviewers, contributors, and curious users.
          </p>
        </div>

        {/* 1 — Document processing */}
        <div style={card}>
          <h2
            className="text-lg font-bold mb-1"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-navy)' }}
          >
            1. Document Processing Pipeline
          </h2>
          <p className="text-sm mb-4" style={{ color: '#5c4a3a' }}>
            Every uploaded file goes through a 5-stage background pipeline. Processing is idempotent
            — re-uploading the same file (by SHA-256 hash) returns the existing document instantly.
          </p>
          <PipelineDiagram />
          <div
            className="mt-4 p-3 rounded-lg text-xs leading-relaxed"
            style={{ ...sectionCard, ...mono }}
          >
            <strong>Why pgvector over Pinecone?</strong> Fewer moving parts, transactional
            consistency with the rest of the data model, and user-scoped WHERE clauses are native
            SQL — no client-side filtering needed. See{' '}
            <span style={{ color: 'var(--retro-navy)' }}>
              docs/adr/0001-custom-rag-vs-langchain.md
            </span>{' '}
            for the full decision record.
          </div>
        </div>

        {/* 2 — RAG pipeline */}
        <div style={card}>
          <h2
            className="text-lg font-bold mb-1"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-navy)' }}
          >
            2. RAG Query Pipeline
          </h2>
          <p className="text-sm mb-4" style={{ color: '#5c4a3a' }}>
            Each question passes through 8 stages. The semantic cache (Redis) short-circuits the
            pipeline for repeated questions; MMR reranking ensures diverse, non-redundant context
            chunks reach the LLM.
          </p>
          <RagDiagram />

          <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="p-3 rounded-lg" style={sectionCard}>
              <p
                className="font-bold mb-1"
                style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
              >
                MMR Reranking
              </p>
              <p style={{ color: '#5c4a3a' }}>
                Maximal Marginal Relevance selects chunks that are both relevant to the query and
                dissimilar to already-selected chunks (Jaccard overlap). Improves context recall by
                14% vs naive top-k on the eval dataset.
              </p>
            </div>
            <div className="p-3 rounded-lg" style={sectionCard}>
              <p
                className="font-bold mb-1"
                style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
              >
                Query Expansion
              </p>
              <p style={{ color: '#5c4a3a' }}>
                The original question is rephrased into 2–3 variants by the LLM. Each variant is
                embedded and searched separately; new chunks are merged before MMR. Results are
                cached with an LRU-eviction policy (500 entries max).
              </p>
            </div>
            <div className="p-3 rounded-lg" style={sectionCard}>
              <p
                className="font-bold mb-1"
                style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
              >
                Adaptive Difficulty
              </p>
              <p style={{ color: '#5c4a3a' }}>
                The average SM-2 easiness factor across a user's reviewed flashcards is computed and
                mapped to BEGINNER / INTERMEDIATE / ADVANCED. A one-sentence difficulty hint is
                injected into the system prompt automatically.
              </p>
            </div>
            <div className="p-3 rounded-lg" style={sectionCard}>
              <p
                className="font-bold mb-1"
                style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
              >
                SSE Streaming
              </p>
              <p style={{ color: '#5c4a3a' }}>
                <span style={mono}>GET /study/query/stream</span> streams LLM tokens via Server-Sent
                Events. Context retrieval and MMR run first (non-streaming), then tokens are
                forwarded as <span style={mono}>{'{"token":"..."}'}</span> events with a final{' '}
                <span style={mono}>{'{"done":true}'}</span> completion event.
              </p>
            </div>
          </div>
        </div>

        {/* 3 — Spaced repetition */}
        <div style={card}>
          <h2
            className="text-lg font-bold mb-1"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-navy)' }}
          >
            3. Spaced Repetition (SM-2 Algorithm)
          </h2>
          <p className="text-sm mb-4" style={{ color: '#5c4a3a' }}>
            Flashcards are scheduled using the SuperMemo SM-2 algorithm. Each review updates the
            card's <em>easiness factor</em> (EF, default 2.5) and <em>interval</em>
            based on a 0–5 quality rating. The chart shows how review intervals grow exponentially
            for a card rated "good" (quality=4) every time.
          </p>
          <Sm2Diagram />
          <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="p-3 rounded-lg" style={sectionCard}>
              <p
                className="font-bold mb-1"
                style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-ink)' }}
              >
                Gap Detection
              </p>
              <p style={{ color: '#5c4a3a' }}>
                <span style={mono}>services/gap_detection.py</span> groups cards with EF &lt; 2.0 by
                source document, showing which topics the student is consistently struggling with.
                Surfaced in the Study page sidebar.
              </p>
            </div>
            <div className="p-3 rounded-lg" style={sectionCard}>
              <p
                className="font-bold mb-1"
                style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-ink)' }}
              >
                FSRS-4.5 (stretch)
              </p>
              <p style={{ color: '#5c4a3a' }}>
                The newer Free Spaced Repetition Scheduler (FSRS-4.5) is implemented in
                <span style={mono}> services/fsrs.py</span> as an alternative to SM-2. Flashcards
                can be exported in FSRS-compatible JSON or Anki-importable format via{' '}
                <span style={mono}>GET /study/flashcards/export</span>.
              </p>
            </div>
          </div>
        </div>

        {/* 4 — Collaborative editor */}
        <div style={card}>
          <h2
            className="text-lg font-bold mb-1"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-navy)' }}
          >
            4. Real-time Collaborative Editor
          </h2>
          <p className="text-sm mb-4" style={{ color: '#5c4a3a' }}>
            StudyDocs uses the <strong>Yjs CRDT</strong> protocol over WebSockets so multiple users
            can edit the same document simultaneously without conflicts. The backend relay is
            stateless — it broadcasts Yjs binary messages via Redis pub/sub.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            {[
              {
                title: 'Yjs CRDT',
                body: 'Conflict-free replicated data type. Each operation is commutative and idempotent — merging concurrent edits always converges to the same result regardless of order.',
              },
              {
                title: 'Redis pub/sub fan-out',
                body: 'Each message is published to a Redis channel (collab:{doc_id}). All connected API instances subscribe and forward to their local WebSocket connections — horizontally scalable with zero shared in-memory state.',
              },
              {
                title: 'Persistence',
                body: 'When the last user leaves a document, the final Yjs binary state is persisted to the editor_documents.yjs_state column. New joiners receive this blob immediately on connect to catch up.',
              },
            ].map((item, i) => (
              <div key={i} className="p-3 rounded-lg" style={sectionCard}>
                <p
                  className="font-bold mb-1"
                  style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-ink)' }}
                >
                  {item.title}
                </p>
                <p style={{ color: '#5c4a3a' }}>{item.body}</p>
              </div>
            ))}
          </div>
        </div>

        {/* 5 — RAG quality */}
        <div style={card}>
          <h2
            className="text-lg font-bold mb-1"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-navy)' }}
          >
            5. RAG Quality Evaluation
          </h2>
          <p className="text-sm mb-4" style={{ color: '#5c4a3a' }}>
            A 20-question benchmark dataset spans 12 academic domains. Metrics are computed
            deterministically — no LLM calls needed for the offline eval run.
          </p>
          <div className="overflow-x-auto">
            <table className="text-xs w-full" style={{ borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ backgroundColor: '#e5e0cc' }}>
                  {['Metric', 'Score', 'What it measures'].map((h) => (
                    <th
                      key={h}
                      className="px-3 py-2 text-left"
                      style={{
                        color: 'var(--retro-ink)',
                        fontFamily: "'Patrick Hand', cursive",
                        border: '1px solid #d4cdb8',
                      }}
                    >
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[
                  [
                    'Context Precision',
                    '0.950',
                    'Retrieved chunks that actually contain the answer',
                  ],
                  ['Context Recall', '0.617', 'Answer sentences covered by retrieved chunks'],
                  [
                    'Answer Faithfulness',
                    '0.983',
                    'LLM answer grounded in retrieved context (no hallucination)',
                  ],
                  ['Answer Relevance', '0.333', 'Answer directly addresses the question'],
                  ['Overall', '0.753', 'Harmonic mean of all metrics'],
                ].map(([m, s, d], i) => (
                  <tr
                    key={i}
                    style={{
                      backgroundColor:
                        i % 2 === 0 ? 'var(--retro-graph-bg)' : 'var(--retro-paper-dark)',
                      border: '1px solid #d4cdb8',
                    }}
                  >
                    <td
                      className="px-3 py-2 font-semibold"
                      style={{ ...mono, color: 'var(--retro-ink)' }}
                    >
                      {m}
                    </td>
                    <td className="px-3 py-2">
                      <span style={badge('#166534', 'rgba(22,163,74,0.12)')}>{s}</span>
                    </td>
                    <td className="px-3 py-2" style={{ color: '#5c4a3a' }}>
                      {d}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs mt-3" style={{ color: '#6b5c4e' }}>
            Run <span style={mono}>make eval-offline</span> to reproduce. Live scores available at{' '}
            <span style={mono}>/internal/eval/results</span> and displayed in the{' '}
            <a href="/eval" style={{ color: 'var(--retro-navy)' }}>
              Eval Dashboard
            </a>
            .
          </p>
        </div>
      </div>
    </Layout>
  );
};
