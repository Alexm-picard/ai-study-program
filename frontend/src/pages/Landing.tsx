import { useState, useEffect } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';

// ── Google Fonts injection ────────────────────────────────────────────────────

function useRetroFonts() {
  useEffect(() => {
    const id = 'retro-fonts-link';
    if (document.getElementById(id)) return;
    const link = document.createElement('link');
    link.id = id;
    link.rel = 'stylesheet';
    link.href =
      'https://fonts.googleapis.com/css2?family=Kalam:wght@300;400;700&family=Patrick+Hand&display=swap';
    document.head.appendChild(link);
    return () => {
      const el = document.getElementById(id);
      if (el) el.remove();
    };
  }, []);
}

// ── Design tokens ─────────────────────────────────────────────────────────────

const C = {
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
  paperClip: '#94a3b8',
};

// ── CSS-in-JS keyframes injected once ─────────────────────────────────────────

function useRetroKeyframes() {
  useEffect(() => {
    const id = 'retro-keyframes';
    if (document.getElementById(id)) return;
    const style = document.createElement('style');
    style.id = id;
    style.textContent = `
      @keyframes wiggle {
        0%, 100% { transform: rotate(var(--base-rot, -2deg)); }
        25%       { transform: rotate(calc(var(--base-rot, -2deg) + 3deg)); }
        75%       { transform: rotate(calc(var(--base-rot, -2deg) - 3deg)); }
      }
      @keyframes peel {
        0%   { transform: rotate(var(--base-rot, -2deg)) scale(1); }
        100% { transform: rotate(calc(var(--base-rot, -2deg) + 4deg)) scale(1.04) translateY(-4px); }
      }
      @keyframes float-slow {
        0%, 100% { transform: translateY(0px) rotate(var(--base-rot, 3deg)); }
        50%       { transform: translateY(-8px) rotate(var(--base-rot, 3deg)); }
      }
      @keyframes chalk-draw {
        from { stroke-dashoffset: 400; opacity: 0.3; }
        to   { stroke-dashoffset: 0;   opacity: 1; }
      }
      .sticky-wiggle:hover {
        animation: wiggle 0.4s ease-in-out forwards;
      }
      .sticky-peel:hover {
        animation: peel 0.25s ease-out forwards;
      }
      .card-float {
        animation: float-slow 4s ease-in-out infinite;
      }
      @media (prefers-reduced-motion: reduce) {
        .sticky-wiggle:hover,
        .sticky-peel:hover,
        .card-float {
          animation: none !important;
        }
      }
    `;
    document.head.appendChild(style);
    return () => {
      const el = document.getElementById(id);
      if (el) el.remove();
    };
  }, []);
}

// ── Notebook paper background ─────────────────────────────────────────────────

const notebookBg = {
  backgroundColor: C.cream,
  backgroundImage: [
    // Horizontal rule lines every 32px
    `repeating-linear-gradient(
      to bottom,
      transparent,
      transparent 31px,
      ${C.ruleLine} 31px,
      ${C.ruleLine} 32px
    )`,
    // Left margin red line at 52px
    `linear-gradient(
      to right,
      transparent 51px,
      ${C.ruleMargin} 51px,
      ${C.ruleMargin} 53px,
      transparent 53px
    )`,
  ].join(', '),
} as const;

// ── Graph paper background ────────────────────────────────────────────────────

const graphBg = {
  backgroundColor: C.graphBg,
  backgroundImage: [
    `repeating-linear-gradient(
      to right,
      ${C.graphLine},
      ${C.graphLine} 1px,
      transparent 1px,
      transparent 24px
    )`,
    `repeating-linear-gradient(
      to bottom,
      ${C.graphLine},
      ${C.graphLine} 1px,
      transparent 1px,
      transparent 24px
    )`,
  ].join(', '),
} as const;

// ── Tape strip ────────────────────────────────────────────────────────────────

function Tape({ rotate = 0, top = -10, left = '50%', width = 60 }: {
  rotate?: number;
  top?: number;
  left?: string | number;
  width?: number;
}) {
  return (
    <div
      aria-hidden="true"
      style={{
        position: 'absolute',
        top,
        left,
        transform: `translateX(-50%) rotate(${rotate}deg)`,
        width,
        height: 18,
        backgroundColor: C.tape,
        border: '1px solid rgba(202,185,84,0.5)',
        borderRadius: 2,
        pointerEvents: 'none',
        zIndex: 10,
      }}
    />
  );
}

// ── Three-hole punch ──────────────────────────────────────────────────────────

function HolePunch() {
  const positions = [120, 300, 480, 660, 840, 1020, 1200];
  return (
    <div
      aria-hidden="true"
      style={{
        position: 'absolute',
        left: 18,
        top: 0,
        bottom: 0,
        width: 20,
        pointerEvents: 'none',
        zIndex: 5,
      }}
    >
      {positions.map((top) => (
        <div
          key={top}
          style={{
            position: 'absolute',
            top,
            left: 0,
            width: 18,
            height: 18,
            borderRadius: '50%',
            backgroundColor: 'rgba(210,200,188,0.8)',
            border: '1px solid rgba(180,170,158,0.6)',
            boxShadow: 'inset 0 1px 3px rgba(0,0,0,0.12)',
          }}
        />
      ))}
    </div>
  );
}

// ── Paper clip SVG ────────────────────────────────────────────────────────────

function PaperClip({ style }: { style?: React.CSSProperties }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 60"
      width="16"
      height="40"
      style={{ color: C.paperClip, ...style }}
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
    >
      <path d="M12 4 C6 4 4 8 4 12 L4 46 C4 52 8 56 14 56 C20 56 22 52 22 46 L22 14 C22 10 20 6 14 6 C10 6 8 10 8 14 L8 44 C8 48 10 50 12 50 C14 50 16 48 16 44 L16 16" />
    </svg>
  );
}

// ── Sticky note ───────────────────────────────────────────────────────────────

interface StickyNoteProps {
  color?: string;
  rotate?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
  className?: string;
  hasTape?: boolean;
  tapeRotate?: number;
  onClick?: () => void;
}

function StickyNote({
  color = C.stickyYellow,
  rotate = -2,
  children,
  style,
  className = '',
  hasTape = false,
  tapeRotate = 0,
  onClick,
}: StickyNoteProps) {
  return (
    <div
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={onClick ? (e) => { if (e.key === 'Enter' || e.key === ' ') onClick(); } : undefined}
      onClick={onClick}
      className={`sticky-wiggle sticky-peel ${className}`}
      style={{
        position: 'relative',
        backgroundColor: color,
        borderRadius: 2,
        padding: '16px 18px',
        boxShadow:
          '2px 3px 8px rgba(0,0,0,0.15), 0 1px 0 rgba(255,255,255,0.5) inset',
        transform: `rotate(${rotate}deg)`,
        ['--base-rot' as string]: `${rotate}deg`,
        cursor: onClick ? 'pointer' : 'default',
        ...style,
      }}
    >
      {hasTape && (
        <Tape rotate={tapeRotate} top={-10} left="50%" width={54} />
      )}
      {children}
    </div>
  );
}

// ── Index card ────────────────────────────────────────────────────────────────

function IndexCard({
  children,
  rotate = 0,
  style,
  className = '',
}: {
  children: React.ReactNode;
  rotate?: number;
  style?: React.CSSProperties;
  className?: string;
}) {
  return (
    <div
      className={className}
      style={{
        backgroundColor: '#fffef8',
        border: '1px solid #e0d9c8',
        borderRadius: 3,
        padding: '20px 24px',
        boxShadow: '3px 4px 12px rgba(0,0,0,0.1), 0 0 0 1px rgba(0,0,0,0.04)',
        transform: `rotate(${rotate}deg)`,
        backgroundImage: `repeating-linear-gradient(
          to bottom,
          transparent,
          transparent 23px,
          rgba(147,197,253,0.35) 23px,
          rgba(147,197,253,0.35) 24px
        )`,
        ...style,
      }}
    >
      {children}
    </div>
  );
}

// ── Chalk arrow SVG ───────────────────────────────────────────────────────────

function ChalkArrow({ direction = 'right' }: { direction?: 'right' | 'down' }) {
  if (direction === 'down') {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 40 60"
        width="30"
        height="45"
        fill="none"
        stroke="rgba(220,220,200,0.6)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <line x1="20" y1="4" x2="20" y2="50" strokeDasharray="6 4" />
        <polyline points="10,40 20,54 30,40" />
      </svg>
    );
  }
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 80 40"
      width="70"
      height="35"
      fill="none"
      stroke="rgba(220,220,200,0.6)"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path
        d="M 4 20 C 20 8, 40 8, 56 20 C 40 30, 20 30, 4 20"
        strokeDasharray="6 4"
        fill="none"
      />
      <polyline points="48,10 60,20 48,30" />
    </svg>
  );
}

// ── Nav ───────────────────────────────────────────────────────────────────────

function RetroNav() {
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 16);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <nav
      role="navigation"
      aria-label="Main navigation"
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        zIndex: 100,
        backgroundColor: scrolled ? 'rgba(250,249,240,0.95)' : 'transparent',
        backdropFilter: scrolled ? 'blur(8px)' : 'none',
        borderBottom: scrolled ? `1px solid ${C.ruleLine}` : '1px solid transparent',
        transition: 'background-color 200ms ease, border-color 200ms ease',
      }}
    >
      <div
        style={{
          maxWidth: 1200,
          margin: '0 auto',
          padding: '0 24px',
          height: 64,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        {/* Brand */}
        <Link
          to="/"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            textDecoration: 'none',
          }}
          aria-label="StudyForesight home"
        >
          {/* Pencil icon */}
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            width="28"
            height="28"
            fill="none"
            stroke={C.marker}
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ flexShrink: 0 }}
          >
            <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
            <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
          </svg>
          <span
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 20,
              fontWeight: 700,
              color: C.ink,
              letterSpacing: '-0.3px',
            }}
          >
            StudyForesight
          </span>
        </Link>

        {/* Desktop nav links */}
        <div
          className="hidden sm:flex"
          style={{ alignItems: 'center', gap: 12 }}
        >
          <Link
            to="/login"
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 15,
              color: C.inkLight,
              textDecoration: 'none',
              padding: '6px 14px',
              borderRadius: 4,
              transition: 'color 150ms ease, background-color 150ms ease',
              cursor: 'pointer',
            }}
            onMouseEnter={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.color = C.navy;
              (e.currentTarget as HTMLAnchorElement).style.backgroundColor =
                'rgba(26,58,92,0.06)';
            }}
            onMouseLeave={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.color = C.inkLight;
              (e.currentTarget as HTMLAnchorElement).style.backgroundColor = 'transparent';
            }}
          >
            Sign In
          </Link>
          <Link
            to="/register"
            style={{
              display: 'inline-block',
              fontFamily: "'Kalam', cursive",
              fontSize: 14,
              fontWeight: 700,
              color: C.ink,
              textDecoration: 'none',
              backgroundColor: C.stickyYellow,
              padding: '8px 20px',
              borderRadius: 3,
              boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
              transform: 'rotate(-1deg)',
              transition: 'transform 150ms ease, box-shadow 150ms ease',
              cursor: 'pointer',
            }}
            onMouseEnter={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.transform = 'rotate(0deg) translateY(-2px)';
              (e.currentTarget as HTMLAnchorElement).style.boxShadow = '3px 5px 0 rgba(0,0,0,0.2)';
            }}
            onMouseLeave={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.transform = 'rotate(-1deg)';
              (e.currentTarget as HTMLAnchorElement).style.boxShadow = '2px 3px 0 rgba(0,0,0,0.18)';
            }}
          >
            Get Started
          </Link>
        </div>

        {/* Mobile nav */}
        <div
          className="flex sm:hidden"
          style={{ alignItems: 'center', gap: 8 }}
        >
          <Link
            to="/login"
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: C.inkLight,
              textDecoration: 'none',
              padding: '4px 10px',
              cursor: 'pointer',
            }}
          >
            Sign In
          </Link>
          <Link
            to="/register"
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 12,
              fontWeight: 700,
              color: C.ink,
              textDecoration: 'none',
              backgroundColor: C.stickyYellow,
              padding: '6px 14px',
              borderRadius: 3,
              boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
              cursor: 'pointer',
            }}
          >
            Get Started
          </Link>
        </div>
      </div>
    </nav>
  );
}

// ── Hero section ──────────────────────────────────────────────────────────────

function HeroSection() {
  return (
    <section
      aria-label="Hero"
      style={{
        ...notebookBg,
        position: 'relative',
        minHeight: '100vh',
        paddingTop: 64,
        overflow: 'hidden',
      }}
    >
      <HolePunch />

      {/* Floating index card — desktop only */}
      <div
        aria-hidden="true"
        className="hidden lg:block card-float"
        style={{
          position: 'absolute',
          top: 140,
          right: 80,
          width: 200,
          ['--base-rot' as string]: '4deg',
          zIndex: 2,
        }}
      >
        <IndexCard rotate={4}>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 11,
              color: C.inkLight,
              margin: '0 0 8px 0',
              textTransform: 'uppercase',
              letterSpacing: '0.08em',
            }}
          >
            Flash Card #1
          </p>
          <p
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 13,
              color: C.ink,
              lineHeight: 1.6,
            }}
          >
            Q: What is the <span style={{ color: C.marker, fontWeight: 700 }}>SM-2</span> algorithm?
          </p>
          <div
            style={{
              marginTop: 10,
              paddingTop: 8,
              borderTop: `1px dashed ${C.ruleLine}`,
            }}
          >
            <p
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: 12,
                color: C.navy,
              }}
            >
              A: Spaced repetition scheduling that optimises long-term memory.
            </p>
          </div>
          <PaperClip
            style={{
              position: 'absolute',
              top: -28,
              right: 18,
              color: C.paperClip,
            }}
          />
        </IndexCard>
      </div>

      {/* Pink sticky — desktop only */}
      <div
        aria-hidden="true"
        className="hidden lg:block"
        style={{
          position: 'absolute',
          bottom: 120,
          right: 100,
          zIndex: 2,
        }}
      >
        <StickyNote color={C.stickyPink} rotate={3} hasTape tapeRotate={-5}>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: '#7f1d1d',
              lineHeight: 1.5,
            }}
          >
            remember to review<br />
            <span style={{ fontFamily: "'Kalam', cursive", fontSize: 15, fontWeight: 700 }}>
              chapter 4!!
            </span>
          </p>
        </StickyNote>
      </div>

      {/* Blue sticky — desktop only */}
      <div
        aria-hidden="true"
        className="hidden lg:block"
        style={{
          position: 'absolute',
          top: 180,
          left: 80,
          zIndex: 2,
        }}
      >
        <StickyNote color={C.stickyBlue} rotate={-3} hasTape tapeRotate={3}>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 12,
              color: '#1e3a5f',
              lineHeight: 1.6,
            }}
          >
            📌 Upload PDFs,<br />
            DOCX, audio,<br />
            images...
          </p>
        </StickyNote>
      </div>

      {/* Main hero content */}
      <div
        style={{
          maxWidth: 780,
          margin: '0 auto',
          padding: '80px 68px 80px 100px',
          position: 'relative',
          zIndex: 3,
        }}
      >
        {/* Line 1 — "Study Smarter" */}
        <h1
          style={{
            fontFamily: "'Kalam', cursive",
            fontSize: 'clamp(42px, 7vw, 80px)',
            fontWeight: 700,
            color: C.ink,
            margin: 0,
            lineHeight: 1.15,
          }}
        >
          Study Smarter
        </h1>

        {/* Line 2 — "Not Harder." on a sticky note */}
        <div
          style={{
            display: 'inline-block',
            backgroundColor: C.stickyYellow,
            padding: '16px 28px 20px',
            borderRadius: '2px',
            boxShadow: '3px 4px 0 rgba(0,0,0,0.10), 6px 8px 16px rgba(0,0,0,0.07)',
            transform: 'rotate(-1.5deg)',
            position: 'relative',
            margin: '8px 0 28px',
          }}
        >
          {/* Scotch tape */}
          <div aria-hidden="true" style={{
            position: 'absolute',
            top: '-11px',
            left: '50%',
            transform: 'translateX(-50%) rotate(1deg)',
            width: '58px',
            height: '20px',
            backgroundColor: 'rgba(255,235,150,0.7)',
            border: '1px solid rgba(200,175,60,0.4)',
            borderRadius: '2px',
          }} />
          <h1
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 'clamp(42px, 7vw, 80px)',
              fontWeight: 700,
              color: C.ink,
              margin: 0,
              lineHeight: 1.15,
              display: 'flex',
              alignItems: 'baseline',
              gap: '0.3em',
              flexWrap: 'wrap',
            }}
          >
            <span style={{ position: 'relative', display: 'inline-flex', alignItems: 'baseline', gap: '0.3em' }}>
              {/* Red highlight spans full "Not Harder." */}
              <span
                aria-hidden="true"
                style={{
                  position: 'absolute',
                  left: '-3px',
                  right: '-3px',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  height: '22%',
                  backgroundColor: 'rgba(239,68,68,0.55)',
                  zIndex: 3,
                  borderRadius: 1,
                }}
              />
              <span style={{ position: 'relative', zIndex: 4, color: C.ink }}>Not</span>
              <span style={{ position: 'relative', zIndex: 4, color: C.ink }}>Harder.</span>
            </span>
          </h1>
        </div>

        {/* Subtitle */}
        <p
          style={{
            fontFamily: "'Patrick Hand', cursive",
            fontSize: 'clamp(16px, 2.2vw, 21px)',
            color: C.inkLight,
            lineHeight: 1.65,
            maxWidth: 520,
            marginBottom: 36,
          }}
        >
          Upload any document — PDFs, notes, textbooks, even audio. StudyForesight
          turns it into flashcards and an AI tutor, automatically.
        </p>

        {/* CTA — styled as yellow sticky note with tape */}
        <div style={{ display: 'inline-block', position: 'relative' }}>
          <Tape rotate={-4} top={-10} left="50%" width={64} />
          <Link
            to="/register"
            style={{
              display: 'inline-block',
              fontFamily: "'Kalam', cursive",
              fontSize: 18,
              fontWeight: 700,
              color: C.ink,
              textDecoration: 'none',
              backgroundColor: C.stickyYellow,
              padding: '14px 36px',
              borderRadius: 3,
              boxShadow: '3px 4px 0 rgba(0,0,0,0.2)',
              transform: 'rotate(-1.5deg)',
              transition: 'transform 150ms ease, box-shadow 150ms ease',
              cursor: 'pointer',
              minHeight: 44,
              minWidth: 44,
            }}
            onMouseEnter={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.transform =
                'rotate(0deg) translateY(-3px)';
              (e.currentTarget as HTMLAnchorElement).style.boxShadow =
                '4px 7px 0 rgba(0,0,0,0.22)';
            }}
            onMouseLeave={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.transform = 'rotate(-1.5deg)';
              (e.currentTarget as HTMLAnchorElement).style.boxShadow =
                '3px 4px 0 rgba(0,0,0,0.2)';
            }}
          >
            Start studying free →
          </Link>
        </div>

        <p
          style={{
            fontFamily: "'Patrick Hand', cursive",
            fontSize: 13,
            color: C.inkLight,
            marginTop: 14,
            opacity: 0.7,
          }}
        >
          No credit card required
        </p>
      </div>
    </section>
  );
}

// ── How It Works — chalkboard ─────────────────────────────────────────────────

function HowItWorksSection() {
  const steps = [
    {
      number: '01',
      title: 'Upload your notes',
      description: 'PDF, DOCX, images, audio — any format. Drag and drop or connect Google Drive.',
    },
    {
      number: '02',
      title: 'AI turns them into flashcards',
      description:
        'StudyForesight extracts key concepts, generates spaced-repetition cards, and builds a searchable index.',
    },
    {
      number: '03',
      title: 'Study with spaced repetition',
      description:
        'The SM-2 algorithm resurfaces cards at exactly the right moment. Your AI tutor cites the exact passage.',
    },
  ];

  return (
    <section
      aria-label="How it works"
      id="how-it-works"
      style={{
        backgroundColor: C.chalkBg,
        padding: '80px 24px',
        position: 'relative',
        overflow: 'hidden',
      }}
    >
      {/* Chalk dust texture overlay */}
      <div
        aria-hidden="true"
        style={{
          position: 'absolute',
          inset: 0,
          backgroundImage: `repeating-linear-gradient(
            0deg,
            transparent,
            transparent 3px,
            rgba(255,255,255,0.012) 3px,
            rgba(255,255,255,0.012) 4px
          )`,
          pointerEvents: 'none',
        }}
      />

      <div
        style={{
          maxWidth: 1100,
          margin: '0 auto',
          position: 'relative',
          zIndex: 1,
        }}
      >
        {/* Section heading — chalk text */}
        <div style={{ textAlign: 'center', marginBottom: 60 }}>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: 'rgba(220,220,200,0.6)',
              textTransform: 'uppercase',
              letterSpacing: '0.15em',
              marginBottom: 10,
            }}
          >
            How it works
          </p>
          <h2
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 'clamp(28px, 4vw, 44px)',
              fontWeight: 700,
              color: 'rgba(240,238,220,0.95)',
              margin: 0,
            }}
          >
            Three steps to mastery
          </h2>
          {/* Chalk underline */}
          <svg
            aria-hidden="true"
            viewBox="0 0 260 12"
            width="260"
            height="12"
            style={{ display: 'block', margin: '10px auto 0' }}
          >
            <path
              d="M 10 8 Q 80 2 130 6 Q 180 10 250 4"
              stroke="rgba(240,220,140,0.5)"
              strokeWidth="2.5"
              fill="none"
              strokeLinecap="round"
              strokeDasharray="6 4"
            />
          </svg>
        </div>

        {/* Steps grid */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
            gap: 24,
            alignItems: 'start',
          }}
        >
          {steps.map((step, i) => (
            <div key={step.number} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
              <IndexCard
                rotate={i === 0 ? -2 : i === 2 ? 2 : 0}
                style={{ width: '100%', maxWidth: 320 }}
              >
                <div
                  style={{
                    fontFamily: "'Kalam', cursive",
                    fontSize: 36,
                    fontWeight: 700,
                    color: C.marker,
                    lineHeight: 1,
                    marginBottom: 12,
                  }}
                >
                  {step.number}
                </div>
                <h3
                  style={{
                    fontFamily: "'Kalam', cursive",
                    fontSize: 18,
                    fontWeight: 700,
                    color: C.ink,
                    margin: '0 0 8px 0',
                  }}
                >
                  {step.title}
                </h3>
                <p
                  style={{
                    fontFamily: "'Patrick Hand', cursive",
                    fontSize: 14,
                    color: C.inkLight,
                    lineHeight: 1.6,
                    margin: 0,
                  }}
                >
                  {step.description}
                </p>
              </IndexCard>

              {/* Arrow between steps */}
              {i < steps.length - 1 && (
                <div
                  aria-hidden="true"
                  className="hidden lg:block"
                  style={{ marginTop: 20 }}
                >
                  <ChalkArrow direction="down" />
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── Features — binder tab system ──────────────────────────────────────────────

const FEATURE_TABS = [
  {
    id: 'flashcards',
    label: 'Flashcards',
    icon: (
      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <rect x="2" y="3" width="20" height="14" rx="2" />
        <line x1="8" y1="21" x2="16" y2="21" />
        <line x1="12" y1="17" x2="12" y2="21" />
      </svg>
    ),
    content: {
      headline: 'AI-generated flashcards',
      body: 'Upload any document and get a full deck of spaced-repetition flashcards — no highlighting, no typing. StudyForesight extracts the key concepts so you can start reviewing immediately.',
      rotate: -2,
      color: C.stickyYellow,
    },
  },
  {
    id: 'chat',
    label: 'AI Chat',
    icon: (
      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
      </svg>
    ),
    content: {
      headline: 'Chat with your documents',
      body: 'Ask anything about your notes, textbooks, or PDFs. StudyForesight retrieves the exact passage and cites its source — so you always know where the answer came from.',
      rotate: 1,
      color: C.stickyPink,
    },
  },
  {
    id: 'drive',
    label: 'Drive Import',
    icon: (
      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
      </svg>
    ),
    content: {
      headline: 'Import from Google Drive',
      body: 'Connect your Google Drive and import files directly — no downloading and re-uploading. Any file in your Drive becomes study material in seconds.',
      rotate: -1,
      color: C.stickyBlue,
    },
  },
] as const;

type FeatureTabId = (typeof FEATURE_TABS)[number]['id'];

function FeaturesSection() {
  const [activeTab, setActiveTab] = useState<FeatureTabId>('flashcards');

  const active = FEATURE_TABS.find((t) => t.id === activeTab)!;

  return (
    <section
      aria-label="Features"
      id="features"
      style={{
        ...graphBg,
        padding: '80px 24px',
        position: 'relative',
      }}
    >
      <div style={{ maxWidth: 900, margin: '0 auto' }}>
        {/* Heading */}
        <div style={{ textAlign: 'center', marginBottom: 48 }}>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: C.inkLight,
              textTransform: 'uppercase',
              letterSpacing: '0.15em',
              marginBottom: 10,
            }}
          >
            Features
          </p>
          <h2
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 'clamp(26px, 3.5vw, 40px)',
              fontWeight: 700,
              color: C.ink,
              margin: 0,
            }}
          >
            Everything you need to actually remember
          </h2>
        </div>

        {/* Binder tab row */}
        <div
          role="tablist"
          aria-label="Feature tabs"
          style={{
            display: 'flex',
            gap: 0,
            marginBottom: -2,
            position: 'relative',
            zIndex: 2,
            flexWrap: 'wrap',
          }}
        >
          {FEATURE_TABS.map((tab) => {
            const isActive = tab.id === activeTab;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={isActive}
                aria-controls={`tab-panel-${tab.id}`}
                id={`tab-${tab.id}`}
                onClick={() => setActiveTab(tab.id)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  fontFamily: "'Patrick Hand', cursive",
                  fontSize: 15,
                  color: isActive ? C.ink : C.inkLight,
                  backgroundColor: isActive ? '#fffef8' : 'rgba(250,249,240,0.7)',
                  border: `1px solid ${isActive ? '#d0c9b8' : 'rgba(208,201,184,0.5)'}`,
                  borderBottom: isActive ? '1px solid #fffef8' : `1px solid #d0c9b8`,
                  borderRadius: '4px 4px 0 0',
                  padding: '10px 22px',
                  cursor: 'pointer',
                  outline: 'none',
                  transition: 'color 150ms ease, background-color 150ms ease',
                  minHeight: 44,
                  fontWeight: isActive ? 700 : 400,
                  transform: isActive ? 'translateY(0)' : 'translateY(3px)',
                  boxShadow: isActive
                    ? '0 -2px 6px rgba(0,0,0,0.07)'
                    : 'none',
                }}
                onFocus={(e) => { (e.currentTarget as HTMLButtonElement).style.outline = `2px solid ${C.navy}`; }}
                onBlur={(e) => { (e.currentTarget as HTMLButtonElement).style.outline = 'none'; }}
              >
                {tab.icon}
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Tab panel */}
        <div
          id={`tab-panel-${active.id}`}
          role="tabpanel"
          aria-labelledby={`tab-${active.id}`}
          style={{
            backgroundColor: '#fffef8',
            border: '1px solid #d0c9b8',
            borderRadius: '0 4px 4px 4px',
            padding: '40px',
            boxShadow: '3px 4px 12px rgba(0,0,0,0.08)',
            position: 'relative',
            zIndex: 1,
            backgroundImage: `repeating-linear-gradient(
              to bottom,
              transparent,
              transparent 31px,
              rgba(147,197,253,0.3) 31px,
              rgba(147,197,253,0.3) 32px
            )`,
          }}
        >
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: 28,
              alignItems: 'flex-start',
            }}
          >
            <StickyNote
              color={active.content.color}
              rotate={active.content.rotate}
              hasTape
              tapeRotate={-3}
              style={{ maxWidth: 380 }}
            >
              <h3
                style={{
                  fontFamily: "'Kalam', cursive",
                  fontSize: 20,
                  fontWeight: 700,
                  color: C.ink,
                  margin: '0 0 8px 0',
                }}
              >
                {active.content.headline}
              </h3>
              <p
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  fontSize: 15,
                  color: C.inkLight,
                  lineHeight: 1.65,
                  margin: 0,
                }}
              >
                {active.content.body}
              </p>
            </StickyNote>

            <Link
              to="/register"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 8,
                fontFamily: "'Patrick Hand', cursive",
                fontSize: 15,
                color: C.navy,
                textDecoration: 'underline',
                textDecorationStyle: 'wavy',
                textDecorationColor: 'rgba(26,58,92,0.4)',
                cursor: 'pointer',
                padding: '8px 0',
                minHeight: 44,
                transition: 'color 150ms ease',
              }}
              onMouseEnter={(e) => {
                (e.currentTarget as HTMLAnchorElement).style.color = C.marker;
              }}
              onMouseLeave={(e) => {
                (e.currentTarget as HTMLAnchorElement).style.color = C.navy;
              }}
            >
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <line x1="5" y1="12" x2="19" y2="12" />
                <polyline points="12 5 19 12 12 19" />
              </svg>
              Try it free
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

// ── AI Chat Preview — worksheet style ─────────────────────────────────────────

function ChatPreviewSection() {
  return (
    <section
      aria-label="AI chat preview"
      style={{
        ...notebookBg,
        padding: '80px 24px',
        position: 'relative',
        overflow: 'hidden',
      }}
    >
      <HolePunch />

      <div style={{ maxWidth: 900, margin: '0 auto', position: 'relative', zIndex: 2 }}>
        {/* Section heading */}
        <div style={{ textAlign: 'center', marginBottom: 52 }}>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: C.inkLight,
              textTransform: 'uppercase',
              letterSpacing: '0.15em',
              marginBottom: 10,
            }}
          >
            AI Tutor
          </p>
          <h2
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 'clamp(26px, 3.5vw, 40px)',
              fontWeight: 700,
              color: C.ink,
              margin: 0,
            }}
          >
            Ask questions. Get cited answers.
          </h2>
        </div>

        {/* Worksheet container */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr auto',
            gap: 32,
            alignItems: 'start',
          }}
        >
          {/* Main chat card */}
          <IndexCard style={{ padding: '32px 32px 32px 60px', position: 'relative' }}>
            {/* Red margin line */}
            <div
              aria-hidden="true"
              style={{
                position: 'absolute',
                top: 0,
                bottom: 0,
                left: 48,
                width: 2,
                backgroundColor: C.ruleMargin,
              }}
            />

            {/* Student question */}
            <div style={{ marginBottom: 24 }}>
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 10,
                  marginBottom: 10,
                }}
              >
                <div
                  style={{
                    width: 28,
                    height: 28,
                    borderRadius: '50%',
                    backgroundColor: C.stickyYellow,
                    border: `2px solid rgba(0,0,0,0.1)`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                  }}
                >
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke={C.ink} strokeWidth="2.5" aria-hidden="true">
                    <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                    <circle cx="12" cy="7" r="4" />
                  </svg>
                </div>
                <span
                  style={{
                    fontFamily: "'Patrick Hand', cursive",
                    fontSize: 12,
                    color: C.inkLight,
                    textTransform: 'uppercase',
                    letterSpacing: '0.08em',
                  }}
                >
                  You
                </span>
              </div>
              <p
                style={{
                  fontFamily: "'Kalam', cursive",
                  fontSize: 16,
                  color: C.ink,
                  margin: 0,
                  lineHeight: 1.6,
                }}
              >
                What is the difference between short-term and long-term memory?
              </p>
            </div>

            {/* AI response */}
            <div
              style={{
                backgroundColor: 'rgba(250,249,240,0.8)',
                borderLeft: `3px solid ${C.navy}`,
                padding: '16px 18px',
                borderRadius: '0 3px 3px 0',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 10,
                  marginBottom: 10,
                }}
              >
                <div
                  style={{
                    width: 28,
                    height: 28,
                    borderRadius: '50%',
                    backgroundColor: C.navy,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                  }}
                >
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="white" strokeWidth="2.5" aria-hidden="true">
                    <path d="M12 2a10 10 0 1 0 10 10H12V2z" />
                    <path d="M12 2a10 10 0 0 1 10 10" />
                  </svg>
                </div>
                <span
                  style={{
                    fontFamily: "'Patrick Hand', cursive",
                    fontSize: 12,
                    color: C.navy,
                    textTransform: 'uppercase',
                    letterSpacing: '0.08em',
                    fontWeight: 700,
                  }}
                >
                  StudyForesight AI
                </span>
              </div>

              <p
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  fontSize: 15,
                  color: C.inkLight,
                  lineHeight: 1.65,
                  margin: '0 0 10px 0',
                }}
              >
                <span
                  style={{
                    backgroundColor: 'rgba(254,240,138,0.8)',
                    borderRadius: 2,
                    padding: '0 3px',
                    color: C.ink,
                    fontWeight: 400,
                  }}
                >
                  Short-term memory
                </span>{' '}
                holds 7±2 items for ~20 seconds, while{' '}
                <span
                  style={{
                    backgroundColor: 'rgba(186,230,253,0.8)',
                    borderRadius: 2,
                    padding: '0 3px',
                    color: C.ink,
                  }}
                >
                  long-term memory
                </span>{' '}
                stores information indefinitely through consolidation.
              </p>

              {/* Source citation */}
              <div
                style={{
                  borderTop: `1px dashed ${C.ruleLine}`,
                  paddingTop: 8,
                  marginTop: 8,
                }}
              >
                <p
                  style={{
                    fontFamily: "'Patrick Hand', cursive",
                    fontSize: 12,
                    color: C.inkLight,
                    margin: 0,
                    opacity: 0.75,
                  }}
                >
                  Source: <em>Cognitive Psychology Notes.pdf — p. 14</em>
                </p>
              </div>
            </div>
          </IndexCard>

          {/* Teacher annotation — desktop only */}
          <div className="hidden lg:block" style={{ paddingTop: 20 }}>
            <StickyNote
              color={C.stickyPink}
              rotate={4}
              hasTape
              tapeRotate={-6}
              style={{ width: 160 }}
            >
              <p
                style={{
                  fontFamily: "'Kalam', cursive",
                  fontSize: 12,
                  color: '#7f1d1d',
                  lineHeight: 1.5,
                  margin: 0,
                }}
              >
                Teacher notes: highlights
                key terms automatically!
              </p>
            </StickyNote>
          </div>
        </div>
      </div>
    </section>
  );
}

// ── Bottom CTA — giant sticky note ────────────────────────────────────────────

function BottomCTASection() {
  return (
    <section
      aria-label="Get started"
      style={{
        ...graphBg,
        padding: '80px 24px',
      }}
    >
      <div
        style={{
          maxWidth: 700,
          margin: '0 auto',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
        }}
      >
        {/* Giant sticky note */}
        <div
          style={{
            position: 'relative',
            backgroundColor: C.stickyYellow,
            borderRadius: 3,
            padding: '52px 52px 48px',
            boxShadow:
              '6px 8px 0 rgba(0,0,0,0.15), 0 1px 0 rgba(255,255,255,0.5) inset',
            transform: 'rotate(-1.5deg)',
            width: '100%',
            textAlign: 'center',
          }}
        >
          {/* Tape strip at top */}
          <Tape rotate={-3} top={-12} left="50%" width={80} />

          <h2
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 'clamp(24px, 4vw, 38px)',
              fontWeight: 700,
              color: C.ink,
              margin: '0 0 16px 0',
              lineHeight: 1.25,
            }}
          >
            Stop rereading.
            <br />
            <span style={{ color: C.navy }}>Start remembering.</span>
          </h2>

          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 'clamp(14px, 2vw, 17px)',
              color: C.inkLight,
              lineHeight: 1.6,
              marginBottom: 36,
              maxWidth: 420,
              marginLeft: 'auto',
              marginRight: 'auto',
            }}
          >
            Join thousands of students who ditched passive re-reading for active,
            AI-assisted learning.
          </p>

          {/* Marker-style CTA button */}
          <Link
            to="/register"
            style={{
              display: 'inline-block',
              fontFamily: "'Kalam', cursive",
              fontSize: 18,
              fontWeight: 700,
              color: '#fff',
              textDecoration: 'none',
              backgroundColor: C.marker,
              padding: '14px 42px',
              borderRadius: 3,
              boxShadow: '3px 4px 0 rgba(0,0,0,0.25)',
              letterSpacing: '0.02em',
              transition: 'transform 150ms ease, box-shadow 150ms ease',
              cursor: 'pointer',
              minHeight: 44,
            }}
            onMouseEnter={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.transform = 'translateY(-3px)';
              (e.currentTarget as HTMLAnchorElement).style.boxShadow =
                '4px 7px 0 rgba(0,0,0,0.25)';
            }}
            onMouseLeave={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.transform = 'translateY(0)';
              (e.currentTarget as HTMLAnchorElement).style.boxShadow =
                '3px 4px 0 rgba(0,0,0,0.25)';
            }}
          >
            Get started — it's free
          </Link>

          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: C.inkLight,
              marginTop: 14,
              opacity: 0.65,
            }}
          >
            Free plan available · No credit card required
          </p>

          {/* Paper clip decoration */}
          <PaperClip
            style={{
              position: 'absolute',
              top: -32,
              right: 40,
              color: C.paperClip,
              transform: 'rotate(8deg)',
            }}
          />
        </div>
      </div>
    </section>
  );
}

// ── Footer ────────────────────────────────────────────────────────────────────

function RetroFooter() {
  return (
    <footer
      style={{
        backgroundColor: C.chalkBg,
        padding: '32px 24px',
        borderTop: `1px solid rgba(255,255,255,0.06)`,
      }}
    >
      <div
        style={{
          maxWidth: 1100,
          margin: '0 auto',
          display: 'flex',
          flexDirection: 'row',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 16,
        }}
      >
        {/* Brand */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            width="20"
            height="20"
            fill="none"
            stroke="rgba(220,220,200,0.6)"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
            <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
          </svg>
          <span
            style={{
              fontFamily: "'Kalam', cursive",
              fontSize: 15,
              color: 'rgba(240,238,220,0.7)',
            }}
          >
            StudyForesight
          </span>
        </div>

        <p
          style={{
            fontFamily: "'Patrick Hand', cursive",
            fontSize: 13,
            color: 'rgba(220,220,200,0.4)',
            margin: 0,
          }}
        >
          &copy; {new Date().getFullYear()} StudyForesight. All rights reserved.
        </p>

        <div style={{ display: 'flex', alignItems: 'center', gap: 20 }}>
          {[
            { to: '/privacy', label: 'Privacy' },
            { to: '/terms', label: 'Terms' },
            { to: '/login', label: 'Sign in' },
            { to: '/register', label: 'Sign up' },
          ].map(({ to, label }) => (
            <Link
              key={to}
              to={to}
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: 13,
                color: 'rgba(220,220,200,0.45)',
                textDecoration: 'none',
                transition: 'color 150ms ease',
                cursor: 'pointer',
              }}
              onMouseEnter={(e) => {
                (e.currentTarget as HTMLAnchorElement).style.color =
                  'rgba(240,238,220,0.8)';
              }}
              onMouseLeave={(e) => {
                (e.currentTarget as HTMLAnchorElement).style.color =
                  'rgba(220,220,200,0.45)';
              }}
            >
              {label}
            </Link>
          ))}
        </div>
      </div>
    </footer>
  );
}

// ── Page root ─────────────────────────────────────────────────────────────────

export const Landing = () => {
  const { user, loading } = useAuth();
  useRetroFonts();
  useRetroKeyframes();

  if (!loading && user) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <div
      style={{
        fontFamily: "'Patrick Hand', cursive",
        color: C.ink,
        minHeight: '100vh',
      }}
    >
      <RetroNav />
      <HeroSection />
      <HowItWorksSection />
      <FeaturesSection />
      <ChatPreviewSection />
      <BottomCTASection />
      <RetroFooter />
    </div>
  );
};
