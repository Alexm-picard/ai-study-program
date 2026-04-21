import { useEffect, useState } from 'react';
import { Layout } from '../components/Layout';
import { api } from '../lib/api';
import {
  sectionCardStyle,
  StatCard,
  ReviewsBarChart,
  RetentionBar,
  KnowledgeGaps,
} from '../features/analytics/index';
import type { AnalyticsData } from '../features/analytics/index';

// ── Main Page ─────────────────────────────────────────────────────────────────

export function Analytics() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    setLoading(true);
    setError(null);

    api.get<AnalyticsData>('/study/analytics')
      .then((res) => {
        if (!cancelled) {
          setData(res.data);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const message =
            err instanceof Error ? err.message : 'Failed to load analytics';
          setError(message);
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const handleRetry = () => {
    setData(null);
    setLoading(true);
    setError(null);

    api.get<AnalyticsData>('/study/analytics')
      .then((res) => {
        setData(res.data);
        setLoading(false);
      })
      .catch((err: unknown) => {
        const message =
          err instanceof Error ? err.message : 'Failed to load analytics';
        setError(message);
        setLoading(false);
      });
  };

  return (
    <Layout>
      {/* Page header */}
      <div className="mb-8">
        <h1
          className="text-3xl font-bold"
          style={{ fontFamily: "'Kalam', cursive", color: '#1c1410' }}
        >
          Study Analytics
        </h1>
        <p
          className="mt-1 text-sm"
          style={{ fontFamily: "'Patrick Hand', cursive", color: '#8a7f6e' }}
        >
          Your learning progress at a glance
        </p>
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
              Failed to load analytics
            </p>
            <p
              className="text-xs mt-0.5"
              style={{ fontFamily: "'Patrick Hand', cursive", color: '#b91c1c' }}
            >
              {error}
            </p>
          </div>
          <button
            onClick={handleRetry}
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

      {/* KPI stat cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <StatCard
          icon="style"
          label="Total Cards"
          value={loading ? '—' : (data?.totalCards ?? 0).toLocaleString()}
          loading={loading}
          iconBg="rgba(26,58,92,0.1)"
          iconColor="#1a3a5c"
        />
        <StatCard
          icon="today"
          label="Due Today"
          value={loading ? '—' : (data?.dueToday ?? 0).toLocaleString()}
          sub={data && data.dueToday > 0 ? 'cards awaiting review' : 'all caught up'}
          loading={loading}
          iconBg="rgba(217,119,6,0.1)"
          iconColor="#d97706"
        />
        <StatCard
          icon="local_fire_department"
          label="Study Streak"
          value={loading ? '—' : `${data?.studyStreakDays ?? 0}d`}
          sub="consecutive days"
          loading={loading}
          iconBg="rgba(220,38,38,0.1)"
          iconColor="#dc2626"
        />
        <StatCard
          icon="quiz"
          label="Total Questions"
          value={loading ? '—' : (data?.totalQuestions ?? 0).toLocaleString()}
          sub={`across ${data?.totalSessions ?? 0} sessions`}
          loading={loading}
          iconBg="rgba(13,148,136,0.1)"
          iconColor="#0d9488"
        />
      </div>

      {/* Main content grid */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <ReviewsBarChart
          data={data?.reviewsByDay ?? []}
          loading={loading}
        />

        <div style={sectionCardStyle} className="p-5">
          <h2
            className="text-base font-bold mb-5"
            style={{ fontFamily: "'Kalam', cursive", color: '#1a3a5c' }}
          >
            Performance Breakdown
          </h2>

          <RetentionBar
            distribution={data?.retentionDistribution ?? null}
            loading={loading}
          />

          <KnowledgeGaps
            gaps={data?.knowledgeGaps ?? []}
            loading={loading}
          />
        </div>
      </div>

      {/* Avg easiness factor footnote */}
      {!loading && data && (
        <p
          className="mt-4 text-xs text-center"
          style={{ fontFamily: "'Patrick Hand', cursive", color: '#8a7f6e' }}
        >
          Average easiness factor: {data.avgEasinessFactor.toFixed(2)} (SM-2 scale 1.3 – 2.5)
        </p>
      )}
    </Layout>
  );
}
