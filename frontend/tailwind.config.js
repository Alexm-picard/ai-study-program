/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // ── Retro paper/notebook ────────────────────────────────────────────
        paper:          '#faf9f0',
        'paper-light':  '#fffef8',
        'paper-dark':   '#f5f3e8',
        cream:          '#f8f7ee',
        'cream-border': '#e0d9c8',
        tan:            '#d4cdb8',
        'tan-dark':     '#c4b89a',
        // ── Ink colors ──────────────────────────────────────────────────────
        ink:            '#1c1410',
        'ink-mid':      '#3d2c22',
        'ink-light':    '#5c4a3a',
        muted:          '#8a7f6e',
        'muted-dark':   '#6b5c4e',
        // ── Brand navy ──────────────────────────────────────────────────────
        navy:           '#1a3a5c',
        // ── Sticky note yellow ──────────────────────────────────────────────
        sticky:         '#fef08a',
        'sticky-border':'#fde68a',
        // ── Legacy aliases (kept for backward compat with existing components)
        graphBg:        '#f8f7ee',
        inkLight:       '#3d2c22',
        marker:         '#c0392b',
        chalkBg:        '#1e3320',
        chalkBgLight:   '#243d29',
        stickyYellow:   '#fef08a',
        stickyPink:     '#fda4af',
        stickyBlue:     '#bae6fd',
        paperClip:      '#94a3b8',
        ruleLine:       'rgba(147,197,253,0.4)',
        ruleMargin:     'rgba(239,68,68,0.35)',
        graphLine:      'rgba(99,102,241,0.12)',
        borderRetro:    '#e0d9c8',
        tapeYellow:     'rgba(254,240,138,0.75)',
      },
      fontFamily: {
        hand:      ["'Patrick Hand'", 'cursive'],
        kalam:     ["'Kalam'", 'cursive'],
        patrick:   ["'Patrick Hand'", 'cursive'],
        headline:  ["'Kalam'", 'cursive'],
        body:      ["'Patrick Hand'", "'Inter'", 'system-ui', 'sans-serif'],
      },
      spacing: {
        'rule':   '32px',
        'margin': '52px',
        'grid':   '24px',
      },
      borderRadius: {
        'retro':    '3px',
        'retro-lg': '4px',
        'retro-sm': '2px',
      },
      boxShadow: {
        'retro':       '2px 3px 8px rgba(0,0,0,0.07)',
        'retro-sm':    '2px 3px 6px rgba(0,0,0,0.07)',
        'retro-md':    '3px 4px 12px rgba(0,0,0,0.1)',
        'sticky':      '2px 3px 0 rgba(0,0,0,0.15)',
        'sticky-full': '2px 3px 8px rgba(0,0,0,0.15), 0 1px 0 rgba(255,255,255,0.5) inset',
        'sticky-lg':   '6px 8px 0 rgba(0,0,0,0.15), 0 1px 0 rgba(255,255,255,0.5) inset',
        'stamp':       '2px 3px 0 rgba(0,0,0,0.18)',
        'stamp-hover': '3px 5px 0 rgba(0,0,0,0.2)',
      },
    },
  },
  plugins: [],
}
