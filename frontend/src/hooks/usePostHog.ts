/**
 * PostHog hooks for page view tracking and feature flags.
 *
 * All hooks are safe to use even when PostHog is not initialised —
 * they simply become no-ops or return sensible defaults.
 */

import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import posthog from 'posthog-js';

/**
 * Captures a `$pageview` event whenever the route changes.
 * Place this hook inside a component that is rendered within <BrowserRouter>.
 *
 * @example
 * // In App.tsx or a top-level layout component:
 * function App() {
 *   usePageView()
 *   return <Routes>...</Routes>
 * }
 */
export function usePageView(): void {
  const location = useLocation();

  useEffect(() => {
    try {
      posthog.capture('$pageview', { path: location.pathname });
    } catch {
      // PostHog not initialised — ignore
    }
  }, [location.pathname]);
}
