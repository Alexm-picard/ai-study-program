import { Link } from 'react-router-dom';
import { C, notebookBgStyle } from '../shared/retroTokens';
import { TapeBadge } from '../../components/retro/TapeBadge';

// ── Internal helpers ──────────────────────────────────────────────────────────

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

function IndexCard({
  children,
  rotate = 0,
  style,
}: {
  children: React.ReactNode;
  rotate?: number;
  style?: React.CSSProperties;
}) {
  return (
    <div
      style={{
        backgroundColor: '#fffef8',
        border: `1px solid ${C.borderColor}`,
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

// ── Hero section ──────────────────────────────────────────────────────────────

export function Hero() {
  return (
    <section
      aria-label="Hero"
      style={{
        ...notebookBgStyle,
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
            style={{ fontFamily: "'Kalam', cursive", fontSize: 13, color: C.ink, lineHeight: 1.6 }}
          >
            Q: What is the <span style={{ color: C.marker, fontWeight: 700 }}>SM-2</span> algorithm?
          </p>
          <div style={{ marginTop: 10, paddingTop: 8, borderTop: `1px dashed ${C.ruleLine}` }}>
            <p style={{ fontFamily: "'Patrick Hand', cursive", fontSize: 12, color: C.navy }}>
              A: Spaced repetition scheduling that optimises long-term memory.
            </p>
          </div>
          <PaperClip style={{ position: 'absolute', top: -28, right: 18, color: C.paperClip }} />
        </IndexCard>
      </div>

      {/* Pink sticky — desktop only */}
      <div
        aria-hidden="true"
        className="hidden lg:block"
        style={{ position: 'absolute', bottom: 120, right: 100, zIndex: 2 }}
      >
        <div
          className="sticky-wiggle sticky-peel"
          style={{
            position: 'relative',
            backgroundColor: C.stickyPink,
            borderRadius: 2,
            padding: '16px 18px',
            boxShadow: 'var(--shadow-sticky)',
            transform: 'rotate(3deg)',
            ['--base-rot' as string]: '3deg',
          }}
        >
          <TapeBadge rotate={-5} top={-10} left="50%" width={54} />
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: C.stickyPinkText,
              lineHeight: 1.5,
            }}
          >
            remember to review
            <br />
            <span style={{ fontFamily: "'Kalam', cursive", fontSize: 15, fontWeight: 700 }}>
              chapter 4!!
            </span>
          </p>
        </div>
      </div>

      {/* Blue sticky — desktop only */}
      <div
        aria-hidden="true"
        className="hidden lg:block"
        style={{ position: 'absolute', top: 180, left: 80, zIndex: 2 }}
      >
        <div
          className="sticky-wiggle sticky-peel"
          style={{
            position: 'relative',
            backgroundColor: C.stickyBlue,
            borderRadius: 2,
            padding: '16px 18px',
            boxShadow: 'var(--shadow-sticky)',
            transform: 'rotate(-3deg)',
            ['--base-rot' as string]: '-3deg',
          }}
        >
          <TapeBadge rotate={3} top={-10} left="50%" width={54} />
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 12,
              color: C.stickyBlueText,
              lineHeight: 1.6,
            }}
          >
            Upload PDFs,
            <br />
            DOCX, audio,
            <br />
            images...
          </p>
        </div>
      </div>

      {/* Main content */}
      <div
        style={{
          maxWidth: 780,
          margin: '0 auto',
          padding: '80px 68px 80px 100px',
          position: 'relative',
          zIndex: 3,
        }}
      >
        <h1
          style={{
            fontFamily: "'Kalam', cursive",
            fontSize: 'clamp(42px, 7vw, 80px)',
            fontWeight: 700,
            // On the page background, follow the theme — was static C.ink
            // (#1c1410) which disappeared on the dark page.
            color: 'var(--retro-ink)',
            margin: 0,
            lineHeight: 1.15,
          }}
        >
          Study Smarter
        </h1>

        {/* "Not Harder." on a sticky note */}
        <div
          style={{
            display: 'inline-block',
            backgroundColor: C.stickyYellow,
            padding: '16px 28px 20px',
            borderRadius: 2,
            boxShadow: '3px 4px 0 rgba(0,0,0,0.10), 6px 8px 16px rgba(0,0,0,0.07)',
            transform: 'rotate(-1.5deg)',
            position: 'relative',
            margin: '8px 0 28px',
          }}
        >
          <div
            aria-hidden="true"
            style={{
              position: 'absolute',
              top: -11,
              left: '50%',
              transform: 'translateX(-50%) rotate(1deg)',
              width: 58,
              height: 20,
              backgroundColor: C.tape,
              border: `1px solid ${C.tapeBorder}`,
              borderRadius: 2,
            }}
          />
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
            <span
              style={{
                position: 'relative',
                display: 'inline-flex',
                alignItems: 'baseline',
                gap: '0.3em',
              }}
            >
              <span
                aria-hidden="true"
                style={{
                  position: 'absolute',
                  left: -3,
                  right: -3,
                  top: '50%',
                  transform: 'translateY(-50%)',
                  height: '22%',
                  backgroundColor: C.highlightStripe,
                  zIndex: 3,
                  borderRadius: 1,
                }}
              />
              <span style={{ position: 'relative', zIndex: 4, color: C.ink }}>Not</span>
              <span style={{ position: 'relative', zIndex: 4, color: C.ink }}>Harder.</span>
            </span>
          </h1>
        </div>

        <p
          style={{
            fontFamily: "'Patrick Hand', cursive",
            fontSize: 'clamp(16px, 2.2vw, 21px)',
            color: 'var(--retro-ink-light)',
            lineHeight: 1.65,
            maxWidth: 520,
            marginBottom: 36,
          }}
        >
          Upload any document — PDFs, notes, textbooks, even audio. StudyForesight turns it into
          flashcards and an AI tutor, automatically.
        </p>

        {/* CTA */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 16,
            flexWrap: 'wrap',
          }}
        >
          <div style={{ display: 'inline-block', position: 'relative' }}>
            <TapeBadge rotate={-4} top={-10} left="50%" width={64} />
            <Link
              to="/register"
              className="cta-sticky"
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
                boxShadow: 'var(--shadow-stamp)',
                transform: 'rotate(-1.5deg)',
                cursor: 'pointer',
                minHeight: 44,
                minWidth: 44,
              }}
            >
              Start studying free →
            </Link>
          </div>

          <Link
            to="/demo"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 16,
              fontWeight: 600,
              color: 'var(--retro-ink-light)',
              textDecoration: 'underline',
              textDecorationColor: 'rgba(60,40,20,0.3)',
              textUnderlineOffset: 4,
              padding: '14px 8px',
              minHeight: 44,
            }}
          >
            See a demo first
          </Link>
        </div>

        <p
          style={{
            fontFamily: "'Patrick Hand', cursive",
            fontSize: 13,
            color: 'var(--retro-ink-light)',
            marginTop: 14,
            opacity: 0.7,
          }}
        >
          No credit card required · No sign-up needed for the demo
        </p>
      </div>
    </section>
  );
}
