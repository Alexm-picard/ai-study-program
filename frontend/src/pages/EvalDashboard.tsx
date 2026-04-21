import { useEffect, useState } from 'react';
import { Layout } from '../components/Layout';
import { api } from '../lib/api';
import {
  cardStyle,
  formatTimestamp,
  formatPct,
  scoreColor,
  OverallScore,
  MetricCard,
  HistoryTable,
  QuestionTable,
  NoResultsState,
} from '../features/eval-dashboard/index';
import type { AggregateMetrics, EvalResult } from '../features/eval-dashboard/index';

// ── Main Page ─────────────────────────────────────────────────────────────────

export function EvalDashboard() {
  const [data, setData] = useState<EvalResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isEmpty, setIsEmpty] = useState(false);

  const fetchData = () => {
    setLoading(true);
    setError(null);
    setIsEmpty(false);

    api
      .get<EvalResult>('/internal/eval/results', {
        headers: { 'X-Internal-Secret': 'dev' },
      })
      .then((res) => {
        if (!res.data || !res.data.latest) {
          setIsEmpty(true);
        } else {
          setData(res.data);
        }
        setLoading(false);
      })
      .catch((err: unknown) => {
        // 404 means no results yet
        const axiosErr = err as { response?: { status?: number } };
        if (axiosErr?.response?.status === 404) {
          setIsEmpty(true);
          setLoading(false);
          return;
        }
        const message = err instanceof Error ? err.message : 'Failed to load eval results';
        setError(message);
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const METRIC_LABELS: Array<{ key: keyof AggregateMetrics; label: string }> = [
    { key: 'contextPrecision', label: 'Context Precision' },
    { key: 'contextRecall', label: 'Context Recall' },
    { key: 'faithfulness', label: 'Faithfulness' },
    { key: 'relevance', label: 'Relevance' },
    { key: 'semanticRelevance', label: 'Semantic Relevance' },
    { key: 'llmFaithfulness', label: 'LLM Faithfulness' },
  ];

  return (
    <Layout>
      {/* Page header */}
      <div className="mb-8 flex items-start gap-3 flex-wrap">
        <div>
          <div className="flex items-center gap-3 mb-1">
            <h1
              className="text-3xl font-bold"
              style={{ fontFamily: "'Kalam', cursive", color: '#1c1410' }}
            >
              RAG Eval Dashboard
            </h1>
            <span
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold"
              style={{ backgroundColor: '#fef3c7', color: '#92400e', border: '1px solid #fde68a', fontFamily: "'Patrick Hand', cursive" }}
            >
              <span
                className="material-symbols-outlined text-[12px]"
                aria-hidden="true"
                style={{ fontVariationSettings: "'FILL' 1" }}
              >
                build
              </span>
              Internal
            </span>
          </div>
          <p
            className="text-sm"
            style={{ fontFamily: "'Patrick Hand', cursive", color: '#8a7f6e' }}
          >
            Retrieval-Augmented Generation quality metrics
          </p>
        </div>

        <button
          onClick={fetchData}
          disabled={loading}
          className="ml-auto flex items-center gap-1.5 px-3 py-2 rounded text-sm font-semibold transition-opacity duration-150 hover:opacity-80 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
          style={{
            backgroundColor: '#1a3a5c',
            color: '#ffffff',
            fontFamily: "'Patrick Hand', cursive",
          }}
          aria-label="Refresh evaluation results"
        >
          <span
            className="material-symbols-outlined text-[16px]"
            aria-hidden="true"
            style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }}
          >
            refresh
          </span>
          Refresh
        </button>
      </div>

      {/* Error state */}
      {error && (
        <div
          className="mb-6 p-5 rounded-lg flex items-start gap-3"
          style={{ backgroundColor: '#fee2e2', border: '1px solid #fecaca' }}
          role="alert"
        >
          <span
            className="material-symbols-outlined text-[20px] flex-shrink-0 mt-0.5"
            style={{ color: '#dc2626', fontVariationSettings: "'FILL' 1" }}
            aria-hidden="true"
          >
            error
          </span>
          <div className="flex-1 min-w-0">
            <p
              className="text-sm font-semibold"
              style={{ fontFamily: "'Patrick Hand', cursive", color: '#991b1b' }}
            >
              Failed to load evaluation results
            </p>
            <p
              className="text-xs mt-0.5"
              style={{ fontFamily: "'Patrick Hand', cursive", color: '#b91c1c' }}
            >
              {error}
            </p>
          </div>
          <button
            onClick={fetchData}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-semibold transition-opacity duration-150 hover:opacity-80 cursor-pointer flex-shrink-0"
            style={{
              backgroundColor: '#dc2626',
              color: '#ffffff',
              fontFamily: "'Patrick Hand', cursive",
            }}
          >
            <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
              refresh
            </span>
            Retry
          </button>
        </div>
      )}

      {/* Empty state */}
      {!loading && !error && isEmpty && <NoResultsState />}

      {/* Content */}
      {(loading || (!error && !isEmpty)) && (
        <>
          {/* Top row: overall score + metadata */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
            {/* Overall score */}
            <OverallScore
              score={data?.latest?.aggregate?.overall ?? 0}
              loading={loading}
            />

            {/* Run metadata */}
            <div style={cardStyle} className="p-5 sm:col-span-2">
              <h2
                className="text-sm font-bold uppercase tracking-wide mb-4"
                style={{ fontFamily: "'Patrick Hand', cursive", color: '#8a7f6e' }}
              >
                Latest Run
              </h2>

              {loading ? (
                <div className="space-y-3">
                  <div className="skeleton h-5 w-48" />
                  <div className="skeleton h-5 w-32" />
                  <div className="skeleton h-5 w-24" />
                </div>
              ) : data?.latest ? (
                <dl className="space-y-2.5">
                  {[
                    { label: 'Timestamp', value: formatTimestamp(data.latest.timestamp) },
                    { label: 'Dataset', value: data.latest.dataset },
                    { label: 'Result count', value: data.resultCount.toString() },
                  ].map(({ label, value }) => (
                    <div key={label} className="flex items-baseline gap-3">
                      <dt
                        className="text-xs uppercase tracking-wide w-28 flex-shrink-0"
                        style={{ fontFamily: "'Patrick Hand', cursive", color: '#8a7f6e' }}
                      >
                        {label}
                      </dt>
                      <dd
                        className="text-sm font-semibold truncate"
                        style={{ fontFamily: "'Patrick Hand', cursive", color: '#1c1410' }}
                      >
                        {value}
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : null}
            </div>
          </div>

          {/* Metric cards grid */}
          <div className="mb-6">
            <h2
              className="text-base font-bold mb-3"
              style={{ fontFamily: "'Kalam', cursive", color: '#1a3a5c' }}
            >
              Metric Breakdown
            </h2>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              {METRIC_LABELS.map(({ key, label }) => (
                <MetricCard
                  key={key}
                  label={label}
                  value={data?.latest?.aggregate?.[key] ?? 0}
                  loading={loading}
                />
              ))}
            </div>
          </div>

          {/* History + per-question tables */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            <HistoryTable
              history={data?.history ?? []}
              loading={loading}
            />
            <QuestionTable
              results={data?.latest?.results ?? []}
              loading={loading}
            />
          </div>
        </>
      )}

      {/* Spin keyframes for refresh button */}
      <style>{`
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
      `}</style>
    </Layout>
  );
}
