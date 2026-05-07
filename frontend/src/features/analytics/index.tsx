import React from 'react';

// ── Types ─────────────────────────────────────────────────────────────────────

export interface DayReview {
  date: string;
  count: number;
}

export interface RetentionDistribution {
  easy: number;
  medium: number;
  hard: number;
}

export interface AnalyticsData {
  reviewsByDay: DayReview[];
  retentionDistribution: RetentionDistribution;
  totalCards: number;
  dueToday: number;
  studyStreakDays: number;
  avgEasinessFactor: number;
  totalSessions: number;
  totalQuestions: number;
  knowledgeGaps: string[];
}

// ── Style constants ───────────────────────────────────────────────────────────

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

export function formatShortDate(dateStr: string): string {
  const d = new Date(dateStr);
  return d.toLocaleDateString('en-US', { month: 'numeric', day: 'numeric' });
}

// ── Stat Card ─────────────────────────────────────────────────────────────────

export function StatCard({
  icon,
  label,
  value,
  sub,
  loading,
  iconBg,
  iconColor,
}: {
  icon: string;
  label: string;
  value: string | number;
  sub?: string;
  loading: boolean;
  iconBg: string;
  iconColor: string;
}) {
  return (
    <div style={cardStyle} className="p-5 flex items-start gap-4">
      <div
        className="w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0"
        style={{ backgroundColor: iconBg }}
      >
        <span
          className="material-symbols-outlined text-[20px]"
          style={{ color: iconColor, fontVariationSettings: "'FILL' 1" }}
          aria-hidden="true"
        >
          {icon}
        </span>
      </div>
      <div className="min-w-0">
        <p
          className="text-xs uppercase tracking-wide font-semibold mb-1"
          style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
        >
          {label}
        </p>
        {loading ? (
          <div className="skeleton h-7 w-16 mb-1" />
        ) : (
          <p
            className="text-2xl font-bold leading-none"
            style={{ fontFamily: "'Kalam', cursive", color: 'var(--retro-ink)' }}
          >
            {value}
          </p>
        )}
        {sub && !loading && (
          <p
            className="text-xs mt-1"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
          >
            {sub}
          </p>
        )}
      </div>
    </div>
  );
}

// ── Bar Chart (CSS-only) ──────────────────────────────────────────────────────

export function ReviewsBarChart({ data, loading }: { data: DayReview[]; loading: boolean }) {
  const maxCount = data.length > 0 ? Math.max(...data.map((d) => d.count), 1) : 1;

  return (
    <div style={sectionCardStyle} className="p-5 h-full">
      <h2
        className="text-base font-bold mb-4"
        style={{ fontFamily: "'Kalam', cursive", color: 'var(--retro-navy)' }}
      >
        Reviews — Last 14 Days
      </h2>

      {loading ? (
        <div className="flex items-end gap-1.5 h-40">
          {Array.from({ length: 14 }).map((_, i) => (
            <div
              key={i}
              className="skeleton flex-1 rounded-t"
              style={{ height: `${Math.random() * 70 + 20}%` }}
            />
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          <div
            className="flex items-end gap-1 h-40 relative"
            role="img"
            aria-label="Bar chart showing review counts over last 14 days"
          >
            <div className="absolute inset-0 flex flex-col justify-between pointer-events-none">
              {[0, 1, 2, 3, 4].map((i) => (
                <div
                  key={i}
                  className="w-full border-t"
                  style={{ borderColor: 'rgba(147,197,253,0.3)' }}
                />
              ))}
            </div>

            {data.map((d) => {
              const heightPct = maxCount > 0 ? (d.count / maxCount) * 100 : 0;
              return (
                <div
                  key={d.date}
                  className="flex-1 flex flex-col items-center justify-end group relative"
                  style={{ height: '100%' }}
                >
                  <div
                    className="absolute bottom-full mb-1.5 left-1/2 -translate-x-1/2 opacity-0 group-hover:opacity-100 transition-opacity duration-150 pointer-events-none z-10"
                    role="tooltip"
                  >
                    <div
                      className="text-xs px-2 py-1 rounded whitespace-nowrap"
                      style={{
                        backgroundColor: 'var(--retro-navy)',
                        color: '#ffffff',
                        fontFamily: "'Patrick Hand', cursive",
                      }}
                    >
                      {d.count} review{d.count !== 1 ? 's' : ''}
                    </div>
                  </div>

                  <div
                    className="w-full rounded-t transition-all duration-300"
                    style={{
                      height: `${Math.max(heightPct, d.count > 0 ? 4 : 0)}%`,
                      backgroundColor: d.count > 0 ? 'var(--retro-navy)' : '#e0d9c8',
                    }}
                  />
                </div>
              );
            })}
          </div>

          <div className="flex gap-1">
            {data.map((d, i) => (
              <div
                key={d.date}
                className="flex-1 text-center"
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  fontSize: '9px',
                  color: 'var(--retro-muted)',
                  visibility: i % 2 === 0 ? 'visible' : 'hidden',
                }}
              >
                {formatShortDate(d.date)}
              </div>
            ))}
          </div>

          <div
            className="text-xs text-center"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
          >
            {data.reduce((sum, d) => sum + d.count, 0)} total reviews in this period
          </div>
        </div>
      )}
    </div>
  );
}

// ── Retention Bar ─────────────────────────────────────────────────────────────

export function RetentionBar({
  distribution,
  loading,
}: {
  distribution: RetentionDistribution | null;
  loading: boolean;
}) {
  const total = distribution ? distribution.easy + distribution.medium + distribution.hard : 0;
  const easyPct = total > 0 ? Math.round((distribution!.easy / total) * 100) : 0;
  const medPct = total > 0 ? Math.round((distribution!.medium / total) * 100) : 0;
  const hardPct = total > 0 ? 100 - easyPct - medPct : 0;

  return (
    <div>
      <h3
        className="text-sm font-bold mb-3"
        style={{ fontFamily: "'Kalam', cursive", color: 'var(--retro-navy)' }}
      >
        Retention Distribution
      </h3>

      {loading ? (
        <div className="skeleton h-8 w-full rounded-full mb-3" />
      ) : total === 0 ? (
        <p
          className="text-sm text-center py-4"
          style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-muted)' }}
        >
          No review data yet
        </p>
      ) : (
        <>
          <div
            className="flex w-full h-8 rounded-full overflow-hidden mb-3"
            role="img"
            aria-label={`Retention: ${easyPct}% easy, ${medPct}% medium, ${hardPct}% hard`}
            style={{ border: '1px solid #d4cdb8' }}
          >
            {easyPct > 0 && (
              <div
                style={{
                  width: `${easyPct}%`,
                  backgroundColor: '#0d9488',
                  transition: 'width 300ms ease',
                }}
                title={`Easy: ${easyPct}%`}
              />
            )}
            {medPct > 0 && (
              <div
                style={{
                  width: `${medPct}%`,
                  backgroundColor: '#d97706',
                  transition: 'width 300ms ease',
                }}
                title={`Medium: ${medPct}%`}
              />
            )}
            {hardPct > 0 && (
              <div
                style={{
                  width: `${hardPct}%`,
                  backgroundColor: '#dc2626',
                  transition: 'width 300ms ease',
                }}
                title={`Hard: ${hardPct}%`}
              />
            )}
          </div>

          <div className="flex items-center gap-4 flex-wrap">
            {[
              { label: 'Easy', pct: easyPct, color: '#0d9488', count: distribution!.easy },
              { label: 'Medium', pct: medPct, color: '#d97706', count: distribution!.medium },
              { label: 'Hard', pct: hardPct, color: '#dc2626', count: distribution!.hard },
            ].map(({ label, pct, color, count }) => (
              <div key={label} className="flex items-center gap-1.5">
                <div
                  className="w-3 h-3 rounded-sm flex-shrink-0"
                  style={{ backgroundColor: color }}
                  aria-hidden="true"
                />
                <span
                  className="text-xs"
                  style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-ink-light)' }}
                >
                  {label} ({count} · {pct}%)
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

// ── Knowledge Gaps ────────────────────────────────────────────────────────────

export function KnowledgeGaps({ gaps, loading }: { gaps: string[]; loading: boolean }) {
  return (
    <div className="mt-5 pt-5" style={{ borderTop: '1px solid #d4cdb8' }}>
      <h3
        className="text-sm font-bold mb-3"
        style={{ fontFamily: "'Kalam', cursive", color: 'var(--retro-navy)' }}
      >
        Knowledge Gaps
      </h3>

      {loading ? (
        <div className="space-y-2">
          {[1, 2, 3].map((i) => (
            <div key={i} className="skeleton h-8 w-full rounded" />
          ))}
        </div>
      ) : gaps.length === 0 ? (
        <div className="flex items-center gap-2.5 py-3">
          <span
            className="material-symbols-outlined text-[20px]"
            style={{ color: '#0d9488', fontVariationSettings: "'FILL' 1" }}
            aria-hidden="true"
          >
            check_circle
          </span>
          <p
            className="text-sm"
            style={{ fontFamily: "'Patrick Hand', cursive", color: 'var(--retro-ink-light)' }}
          >
            No gaps detected — great work!
          </p>
        </div>
      ) : (
        <ul className="space-y-2" aria-label="Knowledge gap areas">
          {gaps.map((gap, i) => (
            <li
              key={i}
              className="flex items-start gap-2.5 px-3 py-2.5 rounded"
              style={{ backgroundColor: '#fee2e2', border: '1px solid #fecaca' }}
            >
              <span
                className="material-symbols-outlined text-[16px] flex-shrink-0 mt-0.5"
                style={{ color: '#dc2626', fontVariationSettings: "'FILL' 1" }}
                aria-hidden="true"
              >
                warning
              </span>
              <span
                className="text-sm"
                style={{ fontFamily: "'Patrick Hand', cursive", color: '#991b1b' }}
              >
                {gap}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
