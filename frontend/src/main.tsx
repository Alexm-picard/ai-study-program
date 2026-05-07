import { StrictMode, useEffect } from 'react';
import { createRoot } from 'react-dom/client';
import { ClerkProvider, useUser } from '@clerk/clerk-react';
import * as Sentry from '@sentry/react';
import posthog from 'posthog-js';
import './index.css';
import App from './App.tsx';

const publishableKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY as string;

// Initialise Sentry (no-op when DSN is missing)
const sentryDsn = import.meta.env.VITE_SENTRY_DSN_FRONTEND;
if (sentryDsn) {
  Sentry.init({
    dsn: sentryDsn,
    integrations: [Sentry.browserTracingIntegration()],
    // 100% sampling in dev; 10% in production to limit overhead, cost, and trace data exposure
    tracesSampleRate: import.meta.env.PROD ? 0.1 : 1.0,
  });
}

// Initialise PostHog (no-op if key is missing)
const posthogKey = import.meta.env.VITE_POSTHOG_KEY;
const posthogHost = import.meta.env.VITE_POSTHOG_HOST || 'https://app.posthog.com';

if (posthogKey) {
  posthog.init(posthogKey, {
    api_host: posthogHost,
    autocapture: true,
    capture_pageview: false, // We handle pageviews manually in PostHogPageView
    // sessionStorage: analytics state does not persist across browser sessions
    // (prevents cross-user linkage on shared/lab computers)
    persistence: 'sessionStorage',
  });
}

/**
 * Identifies the signed-in Clerk user with PostHog.
 * Rendered inside ClerkProvider so useUser() is available.
 * Uses useEffect so identify() runs only when auth state changes,
 * not on every render cycle.
 */
function PostHogIdentify() {
  const { isSignedIn, user } = useUser();

  useEffect(() => {
    if (!posthogKey) return;
    if (isSignedIn && user) {
      // Identify with opaque Clerk ID only — no PII (email/name) sent to PostHog
      posthog.identify(user.id);
    } else {
      posthog.reset();
    }
  }, [isSignedIn, user?.id]);

  return null;
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Sentry.ErrorBoundary fallback={<p>Something went wrong.</p>}>
      <ClerkProvider publishableKey={publishableKey}>
        <PostHogIdentify />
        <App />
      </ClerkProvider>
    </Sentry.ErrorBoundary>
  </StrictMode>,
);
