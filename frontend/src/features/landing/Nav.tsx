import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { C } from '../shared/retroTokens';

export function RetroNav() {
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
        backgroundColor: scrolled ? 'var(--retro-header-bg)' : 'transparent',
        backdropFilter: scrolled ? 'blur(8px)' : 'none',
        borderBottom: scrolled ? '1px solid var(--retro-header-border)' : '1px solid transparent',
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
        <Link
          to="/"
          style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none' }}
          aria-label="StudyForesight home"
        >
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

        <div className="hidden sm:flex" style={{ alignItems: 'center', gap: 12 }}>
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
            }}
            onMouseEnter={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.color = C.navy;
              (e.currentTarget as HTMLAnchorElement).style.backgroundColor = 'rgba(26,58,92,0.06)';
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
            }}
            onMouseEnter={(e) => {
              (e.currentTarget as HTMLAnchorElement).style.transform =
                'rotate(0deg) translateY(-2px)';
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

        <div className="flex sm:hidden" style={{ alignItems: 'center', gap: 8 }}>
          <Link
            to="/login"
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: 13,
              color: C.inkLight,
              textDecoration: 'none',
              padding: '4px 10px',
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
            }}
          >
            Get Started
          </Link>
        </div>
      </div>
    </nav>
  );
}
