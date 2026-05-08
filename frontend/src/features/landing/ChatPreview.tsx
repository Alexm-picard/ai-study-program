import { C } from '../shared/retroTokens';
import { notebookBgStyle as notebookBg, HolePunch, IndexCard, StickyNote } from './primitives';

export function ChatPreviewSection() {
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
              color: 'var(--retro-ink-light)',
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
              color: 'var(--retro-ink)',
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
                  <svg
                    viewBox="0 0 24 24"
                    width="14"
                    height="14"
                    fill="none"
                    stroke={C.ink}
                    strokeWidth="2.5"
                    aria-hidden="true"
                  >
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
                  <svg
                    viewBox="0 0 24 24"
                    width="14"
                    height="14"
                    fill="none"
                    stroke="white"
                    strokeWidth="2.5"
                    aria-hidden="true"
                  >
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
                Teacher notes: highlights key terms automatically!
              </p>
            </StickyNote>
          </div>
        </div>
      </div>
    </section>
  );
}

// ── Bottom CTA — giant sticky note ────────────────────────────────────────────
