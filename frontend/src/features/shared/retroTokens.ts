/**
 * Shared retro design token constants.
 *
 * These mirror the CSS custom properties defined in index.css under :root.
 * Import this object instead of defining local `C = { ... }` objects in page
 * files — that was the anti-pattern we are replacing.
 */
export const C = {
  cream: '#faf9f0',
  ruleLine: 'rgba(147,197,253,0.4)',
  ruleMargin: 'rgba(239,68,68,0.35)',
  stickyYellow: '#fef08a',
  stickyPink: '#fda4af',
  stickyBlue: '#bae6fd',
  chalkBg: '#1e3320',
  chalkBgLight: '#243d29',
  ink: '#1c1410',
  inkLight: '#3d2c22',
  marker: '#c0392b',
  navy: '#1a3a5c',
  graphBg: '#f8f7ee',
  graphLine: 'rgba(99,102,241,0.12)',
  tape: 'rgba(254,240,138,0.75)',
  tapeBorder: 'rgba(200,175,60,0.4)',
  paperClip: '#94a3b8',
  borderColor: '#e0d9c8',
  stickyPinkText: '#7f1d1d',
  stickyBlueText: '#1e3a5f',
  highlightStripe: 'rgba(239,68,68,0.55)',
  chalkSubtitle: 'rgba(220,220,200,0.6)',
  chalkHeading: 'rgba(240,238,220,0.95)',
} as const;

export type RetroPalette = typeof C;

/** Graph paper card background (reused across pages) */
export const graphCardStyle: React.CSSProperties = {
  backgroundColor: C.graphBg,
  backgroundImage: [
    `linear-gradient(${C.graphLine} 1px, transparent 1px)`,
    `linear-gradient(to right, ${C.graphLine} 1px, transparent 1px)`,
  ].join(', '),
  backgroundSize: '24px 24px',
  border: `1px solid ${C.borderColor}`,
  borderRadius: 3,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.08)',
};

/** Notebook-paper background (cream + blue rules + red margin line).
 *
 * References CSS custom properties so the surface flips with the
 * ``.dark`` selector (see :root and .dark in src/index.css). Keep this
 * referenced via ``...notebookBgStyle`` rather than splitting it into
 * inline backgroundColor: C.cream — the JS palette is a single static
 * snapshot and won't react to the theme. */
export const notebookBgStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-cream)',
  backgroundImage: [
    `repeating-linear-gradient(
      to bottom,
      transparent,
      transparent 31px,
      var(--retro-rule-line) 31px,
      var(--retro-rule-line) 32px
    )`,
    `linear-gradient(
      to right,
      transparent 51px,
      var(--retro-rule-margin) 51px,
      var(--retro-rule-margin) 53px,
      transparent 53px
    )`,
  ].join(', '),
};
