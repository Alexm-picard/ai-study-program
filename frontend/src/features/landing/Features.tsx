import { useState } from 'react';
import { Link } from 'react-router-dom';
import { C, graphCardStyle } from '../shared/retroTokens';
import { StickyNote } from '../../components/retro/StickyNote';

// ── Feature tabs definition ────────────────────────────────────────────────────

const FEATURE_TABS = [
  {
    id: 'flashcards' as const,
    label: 'Flashcards',
    icon: (
      <svg
        viewBox="0 0 24 24"
        width="18"
        height="18"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <rect x="2" y="3" width="20" height="14" rx="2" />
        <line x1="8" y1="21" x2="16" y2="21" />
        <line x1="12" y1="17" x2="12" y2="21" />
      </svg>
    ),
    content: {
      headline: 'AI-generated flashcards',
      body: 'Upload any document and get a full deck of spaced-repetition flashcards — no highlighting, no typing. StudyForesight extracts the key concepts so you can start reviewing immediately.',
      rotate: -2 as const,
      color: C.stickyYellow,
    },
  },
  {
    id: 'chat' as const,
    label: 'AI Chat',
    icon: (
      <svg
        viewBox="0 0 24 24"
        width="18"
        height="18"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
      </svg>
    ),
    content: {
      headline: 'Chat with your documents',
      body: 'Ask anything about your notes, textbooks, or PDFs. StudyForesight retrieves the exact passage and cites its source — so you always know where the answer came from.',
      rotate: 1 as const,
      color: C.stickyPink,
    },
  },
  {
    id: 'drive' as const,
    label: 'Drive Import',
    icon: (
      <svg
        viewBox="0 0 24 24"
        width="18"
        height="18"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
      </svg>
    ),
    content: {
      headline: 'Import from Google Drive',
      body: 'Connect your Google Drive and import files directly — no downloading and re-uploading. Any file in your Drive becomes study material in seconds.',
      rotate: -1 as const,
      color: C.stickyBlue,
    },
  },
] as const;

type FeatureTabId = (typeof FEATURE_TABS)[number]['id'];

// ── Component ─────────────────────────────────────────────────────────────────

export function Features() {
  const [activeTab, setActiveTab] = useState<FeatureTabId>('flashcards');
  const active = FEATURE_TABS.find((t) => t.id === activeTab)!;

  return (
    <section
      aria-label="Features"
      id="features"
      style={{
        ...graphCardStyle,
        padding: '80px 24px',
        border: 'none',
        borderRadius: 0,
        boxShadow: 'none',
      }}
    >
      <div style={{ maxWidth: 900, margin: '0 auto' }}>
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
                  borderBottom: isActive ? '1px solid #fffef8' : '1px solid #d0c9b8',
                  borderRadius: '4px 4px 0 0',
                  padding: '10px 22px',
                  cursor: 'pointer',
                  outline: 'none',
                  transition: 'color 150ms ease, background-color 150ms ease',
                  minHeight: 44,
                  fontWeight: isActive ? 700 : 400,
                  transform: isActive ? 'translateY(0)' : 'translateY(3px)',
                  boxShadow: isActive ? '0 -2px 6px rgba(0,0,0,0.07)' : 'none',
                }}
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
            backgroundImage: `repeating-linear-gradient(to bottom, transparent, transparent 31px, rgba(147,197,253,0.3) 31px, rgba(147,197,253,0.3) 32px)`,
          }}
        >
          <div
            style={{ display: 'flex', flexDirection: 'column', gap: 28, alignItems: 'flex-start' }}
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
              <svg
                viewBox="0 0 24 24"
                width="16"
                height="16"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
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
