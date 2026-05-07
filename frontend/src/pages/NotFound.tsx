import { Link } from 'react-router-dom';

/**
 * 404 page shown for any URL that doesn't match a known route.
 *
 * Replaces the previous `<Navigate to="/" replace />` catch-all: redirecting
 * silently to the landing page makes typos, stale bookmarks, and broken
 * third-party links impossible to diagnose. A real 404 page tells the user
 * what happened and gives them an obvious next action.
 *
 * Kept intentionally minimal — no Layout chrome so unauthenticated visitors
 * hitting a bad URL don't see a "log in" CTA on a page that has nothing to
 * do with auth.
 */
export function NotFound() {
  return (
    <main
      id="main-content"
      className="min-h-screen flex items-center justify-center px-6 py-16"
      style={{ backgroundColor: 'var(--retro-cream)' }}
      role="main"
      aria-labelledby="not-found-heading"
    >
      <div className="max-w-md w-full text-center">
        <p
          className="text-sm uppercase tracking-widest mb-4"
          style={{ color: 'var(--retro-muted)' }}
        >
          Error 404
        </p>
        <h1
          id="not-found-heading"
          className="text-5xl font-bold mb-4 font-['Patrick_Hand']"
          style={{ color: 'var(--retro-ink)' }}
        >
          Page not found
        </h1>
        <p className="mb-8 leading-relaxed" style={{ color: 'var(--retro-ink-light)' }}>
          The page you're looking for doesn't exist or has been moved. If you got here from a link
          inside the app, that's on us — let us know.
        </p>
        <div className="flex flex-col sm:flex-row gap-3 justify-center">
          <Link
            to="/"
            className="px-6 py-3 rounded-xl text-white font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2"
            style={{
              backgroundColor: 'var(--retro-navy)',
            }}
          >
            Go to homepage
          </Link>
          <Link
            to="/dashboard"
            className="px-6 py-3 rounded-xl border-2 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2"
            style={{
              borderColor: 'var(--retro-navy)',
              color: 'var(--retro-navy)',
            }}
          >
            Go to dashboard
          </Link>
        </div>
      </div>
    </main>
  );
}

export default NotFound;
