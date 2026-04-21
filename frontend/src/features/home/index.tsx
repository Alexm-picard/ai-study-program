import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { Layout } from '../../components/Layout';
import { useAuth } from '../../contexts/AuthContext';
import { api } from '../../lib/api';
import type { Document, Flashcard, UserPreferences, ChatSession } from '../../types/index';

// ── Helpers ───────────────────────────────────────────────────────────────

export function timeAgo(dateStr: string): string {
  const parsed = new Date(dateStr.endsWith('Z') ? dateStr : dateStr + 'Z');
  const diff = Math.max(0, Date.now() - parsed.getTime());
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return 'Yesterday';
  return `${days} days ago`;
}

export function getDocMeta(fileType: string): { icon: string; bg: string; text: string } {
  switch (fileType.toUpperCase()) {
    case 'PDF':   return { icon: 'picture_as_pdf', bg: 'bg-error-container',     text: 'text-error' };
    case 'DOCX':  return { icon: 'description',    bg: 'bg-primary-container',   text: 'text-on-primary-container' };
    case 'IMAGE': return { icon: 'image',           bg: 'bg-tertiary-container',  text: 'text-on-tertiary-container' };
    case 'AUDIO': return { icon: 'audio_file',      bg: 'bg-secondary-container', text: 'text-on-secondary-container' };
    default:      return { icon: 'article',         bg: 'bg-surface-container',   text: 'text-on-surface-variant' };
  }
}

export function getStatusMeta(status: string): { label: string; chip: string } {
  switch (status.toUpperCase()) {
    case 'COMPLETED':  return { label: 'Ready',      chip: 'chip-success' };
    case 'PROCESSING': return { label: 'Processing', chip: 'chip-warning' };
    case 'PENDING':    return { label: 'Pending',    chip: 'chip-info' };
    case 'FAILED':     return { label: 'Failed',     chip: 'chip-error' };
    default:           return { label: status,       chip: 'chip-muted' };
  }
}

// ── Retro style objects ────────────────────────────────────────────────────

export const graphCardStyle: React.CSSProperties = {
  backgroundColor: '#f8f7ee',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 3,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.08)',
};

// ── Stat card ─────────────────────────────────────────────────────────────

export function StatCard({
  icon,
  label,
  value,
  sub,
  loading,
  to,
  iconBg,
  iconColor,
}: {
  icon: string;
  label: string;
  value: string | number;
  sub?: string;
  loading?: boolean;
  to?: string;
  iconBg?: string;
  iconColor?: string;
}) {
  const inner = (
    <div className="p-5 flex items-start gap-4 transition-all duration-150 hover:shadow-md" style={graphCardStyle}>
      <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${iconBg ?? 'bg-primary/10'}`}>
        <span className={`material-symbols-outlined text-[20px] ${iconColor ?? 'text-primary'}`}>{icon}</span>
      </div>
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide retro-label">{label}</p>
        {loading ? (
          <div className="skeleton h-6 w-16 mt-1 rounded" />
        ) : (
          <p className="text-xl font-bold mt-0.5 leading-none retro-heading">{value}</p>
        )}
        {sub && !loading && (
          <p className="text-xs mt-1 retro-label">{sub}</p>
        )}
      </div>
    </div>
  );
  if (to) return <Link to={to}>{inner}</Link>;
  return inner;
}

// ── Session row ───────────────────────────────────────────────────────────

export const MODE_CHIP: Record<string, string> = {
  socratic_questioning: 'chip-info',
  direct_explanation:   'chip-muted',
  active_recall:        'chip-success',
  flashcard_generation: 'chip-warning',
};
export const MODE_LABELS: Record<string, string> = {
  socratic_questioning: 'Socratic',
  direct_explanation:   'Direct',
  active_recall:        'Recall',
  flashcard_generation: 'Generate',
};

// ── Page ──────────────────────────────────────────────────────────────────
