import type React from 'react';

// ── Style constants (retro notebook theme) ────────────────────────────────────

export const card: React.CSSProperties = {
  backgroundColor: 'var(--retro-graph-bg)',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.07) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.07) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 4,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.07)',
  padding: '1.5rem',
};

export const sectionCard: React.CSSProperties = {
  backgroundColor: 'var(--retro-paper-dark)',
  border: '1px solid #d4cdb8',
  borderRadius: 4,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.07)',
  padding: '1.5rem',
};

export const mono = { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace' };

export const badge = (color: string, bg: string): React.CSSProperties => ({
  display: 'inline-block',
  padding: '2px 10px',
  borderRadius: 9999,
  fontSize: 12,
  fontWeight: 700,
  color,
  backgroundColor: bg,
  fontFamily: "'Patrick Hand', cursive",
});

// ── Diagram: RAG pipeline ─────────────────────────────────────────────────────

export function RagDiagram() {
  const steps = [
    { icon: 'help', label: 'User Question', sub: '≤ 1 000 chars' },
    { icon: 'cached', label: 'Semantic Cache', sub: 'Redis cosine similarity' },
    { icon: 'hub', label: 'Embed + Expand', sub: 'bge-large-en-v1.5 · 1 024-dim' },
    { icon: 'search', label: 'pgvector Search', sub: 'HNSW index · top-10' },
    { icon: 'filter_list', label: 'MMR Rerank', sub: 'Jaccard dedup · top-5' },
    { icon: 'psychology', label: 'Difficulty Hint', sub: 'SM-2 EF → Beginner / Adv' },
    { icon: 'smart_toy', label: 'LLM Generation', sub: 'Cloudflare llama-3.1-8b' },
    { icon: 'style', label: 'Flashcard Gen', sub: 'follow-ups + cards' },
  ];

  return (
    <div className="overflow-x-auto">
      <div className="flex items-start gap-2 min-w-max py-2">
        {steps.map((s, i) => (
          <div key={i} className="flex items-center gap-2">
            <div className="flex flex-col items-center gap-1 w-28">
              <div
                className="w-12 h-12 rounded-full flex items-center justify-center"
                style={{ backgroundColor: 'rgba(26,58,92,0.1)', border: '1px solid #c4b89a' }}
              >
                <span
                  className="material-symbols-outlined text-[20px]"
                  style={{ color: 'var(--retro-navy)' }}
                >
                  {s.icon}
                </span>
              </div>
              <p
                className="text-xs font-semibold text-center leading-tight"
                style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
              >
                {s.label}
              </p>
              <p
                className="text-xs text-center leading-tight"
                style={{ color: '#6b5c4e', fontSize: 10 }}
              >
                {s.sub}
              </p>
            </div>
            {i < steps.length - 1 && (
              <span
                className="material-symbols-outlined text-[18px]"
                style={{ color: '#c4b89a', marginTop: '-1.5rem' }}
              >
                arrow_forward
              </span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

// ── Diagram: SM-2 curve ───────────────────────────────────────────────────────

export function Sm2Diagram() {
  const intervals = [1, 6, 15, 36, 84, 195, 450, 1040] as const;
  // Last element is always defined since intervals is a non-empty const tuple.
  const max = intervals[intervals.length - 1]!;
  const W = 320;
  const H = 120;
  const pad = { t: 12, r: 12, b: 28, l: 40 };
  const chartW = W - pad.l - pad.r;
  const chartH = H - pad.t - pad.b;

  const pts = intervals.map((v, i) => ({
    x: pad.l + (i / (intervals.length - 1)) * chartW,
    y: pad.t + chartH - (v / max) * chartH,
  }));
  const polyline = pts.map((p) => `${p.x},${p.y}`).join(' ');

  return (
    <div>
      <svg width={W} height={H} style={{ overflow: 'visible' }}>
        <line
          x1={pad.l}
          y1={pad.t}
          x2={pad.l}
          y2={pad.t + chartH}
          stroke="#c4b89a"
          strokeWidth={1}
        />
        <line
          x1={pad.l}
          y1={pad.t + chartH}
          x2={pad.l + chartW}
          y2={pad.t + chartH}
          stroke="#c4b89a"
          strokeWidth={1}
        />
        <text
          x={pad.l - 6}
          y={pad.t + chartH / 2}
          fontSize={9}
          fill="#6b5c4e"
          textAnchor="middle"
          transform={`rotate(-90, ${pad.l - 20}, ${pad.t + chartH / 2})`}
        >
          Days until next review
        </text>
        <text x={pad.l + chartW / 2} y={H - 4} fontSize={9} fill="#6b5c4e" textAnchor="middle">
          Repetition #
        </text>
        <polyline
          points={polyline}
          fill="none"
          stroke="#1a3a5c"
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
        {pts.map((p, i) => (
          <g key={i}>
            <circle cx={p.x} cy={p.y} r={3} fill="#1a3a5c" />
            <text x={p.x} y={p.y - 6} fontSize={8} fill="#1c1410" textAnchor="middle">
              {intervals[i]}d
            </text>
          </g>
        ))}
        {pts.map((p, i) => (
          <text
            key={i}
            x={p.x}
            y={pad.t + chartH + 12}
            fontSize={8}
            fill="#6b5c4e"
            textAnchor="middle"
          >
            {i + 1}
          </text>
        ))}
      </svg>
      <p className="text-xs mt-1" style={{ color: '#6b5c4e' }}>
        SM-2 with EF=2.5, quality=4. After 8 reviews: 1 035-day interval.
      </p>
    </div>
  );
}

// ── Diagram: Document processing pipeline ─────────────────────────────────────

export function PipelineDiagram() {
  const stages = [
    {
      title: 'Upload',
      items: ['SHA-256 dedup', 'Supabase Storage', 'Quota check'],
      color: '#dbeafe',
      border: '#93c5fd',
    },
    {
      title: 'Extract',
      items: ['PDF → pypdf', 'Image → RapidOCR', 'Audio → Whisper', 'DOCX → python-docx'],
      color: '#fef9c3',
      border: '#fde047',
    },
    {
      title: 'Chunk',
      items: ['SEMANTIC_PARAGRAPH', 'FIXED_SIZE (OCR/audio)', 'Token count stored'],
      color: '#dcfce7',
      border: '#86efac',
    },
    {
      title: 'Embed',
      items: ['bge-large-en-v1.5', '1 024-dim vectors', 'Cloudflare Workers AI'],
      color: '#ede9fe',
      border: '#c4b5fd',
    },
    {
      title: 'Index',
      items: ['pgvector upsert', 'HNSW index', 'User-scoped filter'],
      color: '#fee2e2',
      border: '#fca5a5',
    },
  ];

  return (
    <div className="flex flex-wrap gap-3">
      {stages.map((s, i) => (
        <div key={i} className="flex items-start gap-2">
          <div
            className="rounded-lg p-3 min-w-[110px]"
            style={{ backgroundColor: s.color, border: `1px solid ${s.border}` }}
          >
            <p
              className="text-xs font-bold mb-2"
              style={{ color: 'var(--retro-ink)', fontFamily: "'Patrick Hand', cursive" }}
            >
              {i + 1}. {s.title}
            </p>
            {s.items.map((item, j) => (
              <p
                key={j}
                className="text-xs leading-snug"
                style={{
                  color: '#374151',
                  fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
                }}
              >
                {item}
              </p>
            ))}
          </div>
          {i < stages.length - 1 && (
            <span
              className="material-symbols-outlined text-[18px] mt-5 flex-shrink-0"
              style={{ color: '#c4b89a' }}
            >
              arrow_forward
            </span>
          )}
        </div>
      ))}
    </div>
  );
}
