import type React from 'react';

// ── Types ─────────────────────────────────────────────────────────────────────

export interface AggregateMetrics {
  contextPrecision: number;
  contextRecall: number;
  faithfulness: number;
  relevance: number;
  semanticRelevance: number;
  llmFaithfulness: number;
  overall: number;
}

export interface PerQuestionResult {
  question: string;
  category: string;
  contextPrecision: number;
  faithfulness: number;
}

export interface EvalLatest {
  timestamp: string;
  dataset: string;
  aggregate: AggregateMetrics;
  results: PerQuestionResult[];
}

export interface HistoryEntry {
  timestamp: string;
  aggregate: { overall: number };
}

export interface EvalResult {
  latest: EvalLatest;
  history: HistoryEntry[];
  resultCount: number;
}

// ── Style constants matching retro notebook theme ─────────────────────────────

export const cardStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-graph-bg)',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.08) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.08) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 4,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.07)',
};

export const sectionCardStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-paper-dark)',
  border: '1px solid #d4cdb8',
  borderRadius: 4,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.07)',
};

// ── Helpers ───────────────────────────────────────────────────────────────────

export function formatTimestamp(ts: string): string {
  const d = new Date(ts.endsWith('Z') ? ts : ts + 'Z');
  return d.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatPct(val: number): string {
  return `${Math.round(val * 100)}%`;
}

export function scoreColor(val: number): { bg: string; text: string; border: string } {
  if (val >= 0.8) return { bg: '#f0fdf4', text: '#166534', border: '#bbf7d0' };
  if (val >= 0.5) return { bg: '#fffbeb', text: '#92400e', border: '#fde68a' };
  return { bg: '#fef2f2', text: '#991b1b', border: '#fecaca' };
}

export function scoreIcon(val: number): string {
  if (val >= 0.8) return 'check_circle';
  if (val >= 0.5) return 'warning';
  return 'error';
}

export function scoreIconColor(val: number): string {
  if (val >= 0.8) return '#16a34a';
  if (val >= 0.5) return '#d97706';
  return '#dc2626';
}

// ── Overall Score Circle ───────────────────────────────────────────────────────

export function OverallScore({ score, loading }: { score: number; loading: boolean }) {
  const { text: textColor } = scoreColor(score);
  const pct = Math.round(score * 100);

  // SVG circle parameters
  const r = 52;
  const circ = 2 * Math.PI * r;
  const filled = (pct / 100) * circ;

  return (
    <div style={cardStyle} className="p-6 flex flex-col items-center gap-3">
      <h2
        className="text-sm font-bold uppercase tracking-wide"
        style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
      >
        Overall RAG Score
      </h2>

      {loading ? (
        <div className="skeleton w-32 h-32 rounded-full" />
      ) : (
        <div className="relative w-32 h-32" role="img" aria-label={`Overall score: ${pct}%`}>
          <svg viewBox="0 0 120 120" className="w-full h-full -rotate-90" aria-hidden="true">
            {/* Background track */}
            <circle cx="60" cy="60" r={r} fill="none" stroke="#e0d9c8" strokeWidth="10" />
            {/* Score arc */}
            <circle
              cx="60"
              cy="60"
              r={r}
              fill="none"
              stroke={score >= 0.8 ? '#16a34a' : score >= 0.5 ? '#d97706' : '#dc2626'}
              strokeWidth="10"
              strokeDasharray={`${filled} ${circ - filled}`}
              strokeLinecap="round"
              style={{ transition: 'stroke-dasharray 600ms ease' }}
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            <span
              className="text-3xl font-bold leading-none"
              style={{ fontFamily: "'Kalam', cursive", color: textColor }}
            >
              {pct}%
            </span>
          </div>
        </div>
      )}

      {!loading && (
        <p
          className="text-xs text-center"
          style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
        >
          {score >= 0.8
            ? 'Excellent quality'
            : score >= 0.5
              ? 'Moderate — review needed'
              : 'Poor — action required'}
        </p>
      )}
    </div>
  );
}

// ── Metric Card ───────────────────────────────────────────────────────────────

export function MetricCard({
  label,
  value,
  loading,
}: {
  label: string;
  value: number;
  loading: boolean;
}) {
  const { bg, text, border } = scoreColor(value);

  return (
    <div
      className="p-4 rounded"
      style={{
        backgroundColor: loading ? 'var(--retro-graph-bg)' : bg,
        border: `1px solid ${loading ? '#e0d9c8' : border}`,
      }}
    >
      <p
        className="text-xs uppercase tracking-wide font-semibold mb-2"
        style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
      >
        {label}
      </p>
      {loading ? (
        <div className="skeleton h-6 w-12" />
      ) : (
        <div className="flex items-center gap-1.5">
          <span
            className="material-symbols-outlined text-[16px]"
            style={{ color: scoreIconColor(value), fontVariationSettings: "'FILL' 1" }}
            aria-hidden="true"
          >
            {scoreIcon(value)}
          </span>
          <span
            className="text-xl font-bold"
            style={{ fontFamily: "'Kalam', cursive", color: text }}
          >
            {formatPct(value)}
          </span>
        </div>
      )}
    </div>
  );
}

// ── History Table ─────────────────────────────────────────────────────────────

export function HistoryTable({ history, loading }: { history: HistoryEntry[]; loading: boolean }) {
  return (
    <div style={sectionCardStyle} className="p-5">
      <h2
        className="text-base font-bold mb-4"
        style={{ fontFamily: "'Kalam', cursive", color: 'var(--retro-navy)' }}
      >
        Score History
      </h2>

      {loading ? (
        <div className="space-y-2">
          {[1, 2, 3].map((i) => (
            <div key={i} className="skeleton h-10 w-full rounded" />
          ))}
        </div>
      ) : history.length === 0 ? (
        <p
          className="text-sm py-4 text-center"
          style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
        >
          No history yet
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label="Score history table">
            <thead>
              <tr style={{ borderBottom: '2px solid #d4cdb8' }}>
                {['Timestamp', 'Overall Score', 'Trend'].map((col) => (
                  <th
                    key={col}
                    className="text-left pb-2 pr-4 font-semibold"
                    style={{
                      fontFamily: "'Patrick Hand', cursive",
                      color: 'var(--retro-muted)',
                      fontSize: '11px',
                      textTransform: 'uppercase',
                      letterSpacing: '0.05em',
                    }}
                  >
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {history.map((entry, idx) => {
                const prev = history[idx + 1];
                const delta = prev ? entry.aggregate.overall - prev.aggregate.overall : null;
                const { text: textColor } = scoreColor(entry.aggregate.overall);

                return (
                  <tr
                    key={entry.timestamp}
                    className="transition-colors duration-150 hover:bg-black/5"
                    style={{ borderBottom: '1px solid #e8e2d0' }}
                  >
                    <td
                      className="py-2.5 pr-4"
                      style={{
                        fontFamily: "'Patrick Hand', cursive",
                        color: 'var(--retro-ink-light)',
                      }}
                    >
                      {formatTimestamp(entry.timestamp)}
                    </td>
                    <td
                      className="py-2.5 pr-4 font-bold"
                      style={{ fontFamily: "'Kalam', cursive", color: textColor }}
                    >
                      {formatPct(entry.aggregate.overall)}
                    </td>
                    <td className="py-2.5">
                      {delta === null ? (
                        <span
                          style={{
                            fontFamily: "'Patrick Hand', cursive",
                            color: 'var(--retro-muted)',
                            fontSize: '12px',
                          }}
                        >
                          baseline
                        </span>
                      ) : (
                        <span
                          className="flex items-center gap-1"
                          style={{
                            color:
                              delta > 0.005
                                ? '#16a34a'
                                : delta < -0.005
                                  ? '#dc2626'
                                  : 'var(--retro-muted)',
                            fontFamily: "'Patrick Hand', cursive",
                            fontSize: '13px',
                          }}
                          aria-label={
                            delta > 0.005 ? 'improved' : delta < -0.005 ? 'declined' : 'stable'
                          }
                        >
                          <span
                            className="material-symbols-outlined text-[14px]"
                            aria-hidden="true"
                            style={{ fontVariationSettings: "'FILL' 1" }}
                          >
                            {delta > 0.005
                              ? 'trending_up'
                              : delta < -0.005
                                ? 'trending_down'
                                : 'trending_flat'}
                          </span>
                          {delta > 0.005 ? '+' : ''}
                          {Math.round(delta * 100)}pp
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Per-question Table ────────────────────────────────────────────────────────

export function QuestionTable({
  results,
  loading,
}: {
  results: PerQuestionResult[];
  loading: boolean;
}) {
  const top10 = results.slice(0, 10);

  return (
    <div style={sectionCardStyle} className="p-5">
      <div className="flex items-center justify-between mb-4">
        <h2
          className="text-base font-bold"
          style={{ fontFamily: "'Kalam', cursive", color: 'var(--retro-navy)' }}
        >
          Per-Question Results
        </h2>
        {!loading && results.length > 10 && (
          <span
            className="text-xs"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
          >
            Top 10 of {results.length}
          </span>
        )}
      </div>

      {loading ? (
        <div className="space-y-2">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="skeleton h-12 w-full rounded" />
          ))}
        </div>
      ) : top10.length === 0 ? (
        <p
          className="text-sm py-4 text-center"
          style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
        >
          No per-question data
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" aria-label="Per-question evaluation results">
            <thead>
              <tr style={{ borderBottom: '2px solid #d4cdb8' }}>
                {['Question', 'Category', 'Precision', 'Faithfulness'].map((col) => (
                  <th
                    key={col}
                    className="text-left pb-2 pr-4 font-semibold"
                    style={{
                      fontFamily: "'Patrick Hand', cursive",
                      color: 'var(--retro-muted)',
                      fontSize: '11px',
                      textTransform: 'uppercase',
                      letterSpacing: '0.05em',
                    }}
                  >
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {top10.map((row, idx) => (
                <tr
                  key={idx}
                  className="transition-colors duration-150 hover:bg-black/5"
                  style={{ borderBottom: '1px solid #e8e2d0' }}
                >
                  <td
                    className="py-2.5 pr-4 max-w-xs"
                    style={{
                      fontFamily: "'Patrick Hand', cursive",
                      color: 'var(--retro-ink-light)',
                    }}
                  >
                    <span className="line-clamp-2">{row.question}</span>
                  </td>
                  <td
                    className="py-2.5 pr-4"
                    style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
                  >
                    <span
                      className="inline-block px-2 py-0.5 rounded text-xs"
                      style={{
                        backgroundColor: 'var(--retro-paper-darker)',
                        color: 'var(--retro-ink-light)',
                      }}
                    >
                      {row.category}
                    </span>
                  </td>
                  <td
                    className="py-2.5 pr-4 font-semibold"
                    style={{
                      fontFamily: "'Patrick Hand', cursive",
                      color: scoreColor(row.contextPrecision).text,
                    }}
                  >
                    {formatPct(row.contextPrecision)}
                  </td>
                  <td
                    className="py-2.5 font-semibold"
                    style={{
                      fontFamily: "'Patrick Hand', cursive",
                      color: scoreColor(row.faithfulness).text,
                    }}
                  >
                    {formatPct(row.faithfulness)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Empty / No-results state ──────────────────────────────────────────────────

export function NoResultsState() {
  return (
    <div style={cardStyle} className="p-10 flex flex-col items-center gap-4 text-center">
      <div
        className="w-16 h-16 rounded-2xl flex items-center justify-center"
        style={{ backgroundColor: 'rgba(26,58,92,0.08)' }}
      >
        <span
          className="material-symbols-outlined text-[32px]"
          style={{ color: 'var(--retro-navy)', fontVariationSettings: "'FILL' 0" }}
          aria-hidden="true"
        >
          lab_profile
        </span>
      </div>
      <div>
        <h2
          className="text-xl font-bold mb-2"
          style={{ fontFamily: "'Kalam', cursive", color: 'var(--retro-ink)' }}
        >
          No evaluation results yet
        </h2>
        <p
          className="text-sm mb-4 max-w-sm mx-auto"
          style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
        >
          Run an offline evaluation to populate this dashboard.
        </p>
        <div
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded font-mono text-sm"
          style={{
            backgroundColor: 'var(--retro-ink)',
            color: '#a5f3fc',
            border: '1px solid #374151',
          }}
        >
          <span
            className="material-symbols-outlined text-[14px]"
            style={{ color: '#6ee7b7', fontVariationSettings: "'FILL' 1" }}
            aria-hidden="true"
          >
            terminal
          </span>
          make eval-offline
        </div>
      </div>
    </div>
  );
}
