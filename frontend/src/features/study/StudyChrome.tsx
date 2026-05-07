/**
 * Small presentational helpers lifted out of pages/Study.tsx so the page
 * file can stay focused on state + orchestration.
 */

export function InlineToast({ message }: { message: string }) {
  if (!message) return null;
  return (
    <div className="fixed top-20 right-6 z-50 toast" role="status" aria-live="polite">
      <span
        className="material-symbols-outlined text-[16px]"
        style={{ fontVariationSettings: "'FILL' 1" }}
        aria-hidden="true"
      >
        check_circle
      </span>
      {message}
    </div>
  );
}

export interface InsightsToggleProps {
  open: boolean;
  onToggle: () => void;
}

export function InsightsToggleButton({ open, onToggle }: InsightsToggleProps) {
  return (
    <div className="flex items-center justify-end mb-2 -mt-2">
      <button
        onClick={onToggle}
        aria-pressed={open}
        className="flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        style={{
          backgroundColor: open ? 'rgba(26,58,92,0.1)' : 'transparent',
          color: 'var(--retro-navy)',
          fontFamily: "'Patrick Hand', cursive",
        }}
      >
        <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
          insights
        </span>
        {open ? 'Hide insights' : 'Show insights'}
      </button>
    </div>
  );
}

/** Human-friendly relative time formatter: "just now", "5m ago", "2h ago", fallback date. */
export function formatRelativeTime(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const diff = now.getTime() - d.getTime();
  if (diff < 60_000) return 'just now';
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`;
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)}h ago`;
  return d.toLocaleDateString();
}
