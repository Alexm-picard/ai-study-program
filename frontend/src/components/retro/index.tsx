/**
 * Retro Primitives Component Library
 *
 * A self-contained set of retro/handwritten-aesthetic UI primitives for
 * StudyForesight. All styling uses Tailwind tokens defined in tailwind.config.js
 * and CSS custom properties from index.css — no hardcoded color values.
 *
 * Exported components:
 *   GraphCard, StickyNote, SectionCard, RuledPaper, TapeBadge,
 *   PaperClip, PageHeading, RetroLabel, Chalkboard
 */

import React from 'react';

// ─────────────────────────────────────────────────────────────────────────────
// GraphCard
// ─────────────────────────────────────────────────────────────────────────────

export interface GraphCardProps {
  className?: string;
  children: React.ReactNode;
  /** Slight rotation applied to the card for a handmade feel */
  rotate?: 'none' | 'left' | 'right';
}

const ROTATE_CLASSES: Record<NonNullable<GraphCardProps['rotate']>, string> = {
  none:  'rotate-0',
  left:  '-rotate-1',
  right: 'rotate-1',
};

/**
 * GraphCard — paper-textured card with a retro drop shadow.
 *
 * Optionally rotated slightly to the left or right to evoke hand-pinned index
 * cards. Defaults to no rotation.
 */
export const GraphCard: React.FC<GraphCardProps> = ({
  className = '',
  children,
  rotate = 'none',
}) => {
  return (
    <div
      className={[
        'bg-paper shadow-retro border border-cream-border rounded p-4',
        ROTATE_CLASSES[rotate],
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {children}
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// StickyNote
// ─────────────────────────────────────────────────────────────────────────────

export interface StickyNoteProps {
  className?: string;
  children: React.ReactNode;
  /** Background colour variant */
  color?: 'yellow' | 'blue' | 'pink';
}

/**
 * StickyNote — coloured sticky-note card.
 *
 * Uses the three canonical sticky-note colours from the design system:
 * yellow (default), blue, and pink. Font is Patrick Hand for the handwritten feel.
 */
export const StickyNote: React.FC<StickyNoteProps> = ({
  className = '',
  children,
  color = 'yellow',
}) => {
  const colorStyle: React.CSSProperties =
    color === 'yellow'
      ? { backgroundColor: 'var(--retro-sticky-yellow)', borderColor: '#fde68a' }
      : color === 'blue'
        ? { backgroundColor: 'var(--retro-sticky-blue)', borderColor: '#93c5fd' }
        : { backgroundColor: 'var(--retro-sticky-pink)', borderColor: '#fca5a5' };

  return (
    <div
      className={['border rounded p-3 font-hand shadow-sticky', className]
        .filter(Boolean)
        .join(' ')}
      style={colorStyle}
    >
      {children}
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// SectionCard
// ─────────────────────────────────────────────────────────────────────────────

export interface SectionCardProps {
  className?: string;
  children: React.ReactNode;
  /** Optional heading rendered above the content */
  title?: string;
}

/**
 * SectionCard — a full-width section container with paper background and
 * retro-small shadow. Optionally renders a `font-kalam` heading above the
 * content area.
 */
export const SectionCard: React.FC<SectionCardProps> = ({
  className = '',
  children,
  title,
}) => {
  return (
    <section
      className={[
        'bg-paper border border-cream-border rounded-lg shadow-retro-sm p-6',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {title !== undefined && (
        <h2 className="font-kalam text-2xl text-navy mb-4">{title}</h2>
      )}
      {children}
    </section>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// RuledPaper
// ─────────────────────────────────────────────────────────────────────────────

export interface RuledPaperProps {
  className?: string;
  children: React.ReactNode;
}

/**
 * RuledPaper — a lined-paper background div.
 *
 * Renders horizontal blue rule lines every 32 px via a repeating linear
 * gradient applied as an inline style. Background colour and font come from
 * Tailwind tokens.
 */
export const RuledPaper: React.FC<RuledPaperProps> = ({
  className = '',
  children,
}) => {
  const ruledStyle: React.CSSProperties = {
    backgroundImage: [
      'repeating-linear-gradient(',
      '  to bottom,',
      '  transparent,',
      '  transparent 31px,',
      '  var(--retro-rule-line) 31px,',
      '  var(--retro-rule-line) 32px',
      ')',
    ].join('\n'),
  };

  return (
    <div
      className={['bg-paper font-hand', className].filter(Boolean).join(' ')}
      style={ruledStyle}
    >
      {children}
    </div>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// TapeBadge
// ─────────────────────────────────────────────────────────────────────────────

export interface TapeBadgeProps {
  children: React.ReactNode;
  className?: string;
}

/**
 * TapeBadge — an inline "tape" label rendered as a slightly rotated badge.
 *
 * Uses a semi-transparent cream background to simulate scotch tape. Pairs well
 * with headings or GraphCard titles.
 */
export const TapeBadge: React.FC<TapeBadgeProps> = ({
  children,
  className = '',
}) => {
  return (
    <span
      className={[
        'bg-cream/70 border border-cream-border px-3 py-0.5 font-hand text-sm',
        '-rotate-1 inline-block',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {children}
    </span>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// PaperClip
// ─────────────────────────────────────────────────────────────────────────────

export interface PaperClipProps {
  className?: string;
  /** Icon size in pixels — sets both width and height. Default: 24 */
  size?: number;
}

/**
 * PaperClip — an SVG paper-clip decorative icon.
 *
 * Rendered in `ink-mid` (#3d2c22) to match the retro ink palette. Pure
 * decorative — aria-hidden is set so screen readers skip it.
 */
export const PaperClip: React.FC<PaperClipProps> = ({
  className = '',
  size = 24,
}) => {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="var(--color-ink-mid, #3d2c22)"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={className}
    >
      {/*
        Paper-clip shape:
        A large oval loop from top-right down to bottom-left, then a smaller
        inner loop forming the classic wire clip silhouette.
      */}
      <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
    </svg>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// PageHeading
// ─────────────────────────────────────────────────────────────────────────────

export interface PageHeadingProps {
  children: React.ReactNode;
  className?: string;
}

/**
 * PageHeading — a Kalam-font page title with a bottom-border underline effect.
 *
 * Uses navy for the text colour and ink-light for the border, matching the
 * retro notebook aesthetic. Includes bottom margin so content below it has
 * natural breathing room.
 */
export const PageHeading: React.FC<PageHeadingProps> = ({
  children,
  className = '',
}) => {
  return (
    <h1
      className={[
        'font-kalam text-3xl text-navy border-b-2 border-ink-light pb-2 mb-6',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {children}
    </h1>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// RetroLabel
// ─────────────────────────────────────────────────────────────────────────────

export interface RetroLabelProps {
  children: React.ReactNode;
  className?: string;
}

/**
 * RetroLabel — a small uppercase label/tag in the muted ink-mid colour.
 *
 * Useful for section sub-headings, metadata annotations, or category tags
 * within retro card layouts.
 */
export const RetroLabel: React.FC<RetroLabelProps> = ({
  children,
  className = '',
}) => {
  return (
    <span
      className={[
        'font-hand text-xs text-ink-mid uppercase tracking-wide',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {children}
    </span>
  );
};

// ─────────────────────────────────────────────────────────────────────────────
// Chalkboard
// ─────────────────────────────────────────────────────────────────────────────

export interface ChalkboardProps {
  className?: string;
  children: React.ReactNode;
}

/**
 * Chalkboard — a navy dark-background panel for high-contrast content areas.
 *
 * Uses the brand navy (#1a3a5c) as the background with paper-coloured text,
 * mimicking a chalkboard or dark announcement board. Font is Patrick Hand for
 * a handwritten on-chalk feel.
 */
export const Chalkboard: React.FC<ChalkboardProps> = ({
  className = '',
  children,
}) => {
  return (
    <div
      className={[
        'bg-navy text-paper rounded-lg p-6 font-hand',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {children}
    </div>
  );
};
