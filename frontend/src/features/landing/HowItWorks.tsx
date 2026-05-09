import { C } from '../shared/retroTokens';
import { Chalkboard } from '../../components/retro/Chalkboard';

const STEPS = [
  {
    number: '01',
    title: 'Upload your notes',
    description: 'PDF, DOCX, images, audio — any format. Drag and drop directly from your device.',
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
        backgroundImage: `repeating-linear-gradient(to bottom, transparent, transparent 23px, rgba(147,197,253,0.35) 23px, rgba(147,197,253,0.35) 24px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
}

function ChalkArrowDown() {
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

export function HowItWorks() {
  return (
    <Chalkboard as="section" aria-label="How it works" style={{ padding: '80px 24px' }}>
      <div style={{ maxWidth: 1100, margin: '0 auto' }}>
        <div style={{ textAlign: 'center', marginBottom: 60 }}>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: C.chalkSubtitle,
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
              color: C.chalkHeading,
              margin: 0,
            }}
          >
            Three steps to mastery
          </h2>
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

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
            gap: 24,
            alignItems: 'start',
          }}
        >
          {STEPS.map((step, i) => (
            <div
              key={step.number}
              style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}
            >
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
              {i < STEPS.length - 1 && (
                <div aria-hidden="true" className="hidden lg:block" style={{ marginTop: 20 }}>
                  <ChalkArrowDown />
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </Chalkboard>
  );
}
