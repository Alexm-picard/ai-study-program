import { Link } from 'react-router-dom';
import { C, graphCardStyle } from '../shared/retroTokens';
import { Tape, PaperClip } from './primitives';

export function BottomCTASection() {
  return (
    <section
      aria-label="Get started"
      style={{ ...graphCardStyle, padding: '80px 24px', border: 'none', borderRadius: 0 }}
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
        <div
          style={{
            position: 'relative',
            backgroundColor: C.stickyYellow,
            borderRadius: 3,
            padding: '52px 52px 48px',
            boxShadow: '6px 8px 0 rgba(0,0,0,0.15), 0 1px 0 rgba(255,255,255,0.5) inset',
            transform: 'rotate(-1.5deg)',
            width: '100%',
            textAlign: 'center',
          }}
        >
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
            Join thousands of students who ditched passive re-reading for active, AI-assisted
            learning.
          </p>

          <Link
            to="/register"
            className="cta-sticky"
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
              minHeight: 44,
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
