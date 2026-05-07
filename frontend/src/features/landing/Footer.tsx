import { Link } from 'react-router-dom';
import { C } from '../shared/retroTokens';

export function RetroFooter() {
  return (
    <footer
      style={{
        backgroundColor: C.chalkBg,
        padding: '32px 24px',
        borderTop: 'rgba(255,255,255,0.06) 1px solid',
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
            style={{ fontFamily: "'Kalam', cursive", fontSize: 15, color: 'rgba(240,238,220,0.7)' }}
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
              }}
              onMouseEnter={(e) => {
                (e.currentTarget as HTMLAnchorElement).style.color = 'rgba(240,238,220,0.8)';
              }}
              onMouseLeave={(e) => {
                (e.currentTarget as HTMLAnchorElement).style.color = 'rgba(220,220,200,0.45)';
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
