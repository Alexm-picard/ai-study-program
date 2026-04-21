import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
  /** Custom fallback UI. If omitted, the default error card is shown. */
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

/**
 * Per-route error boundary.
 *
 * Catches render errors within a single route so the rest of the app keeps
 * working.  Provides a "Try Again" button that resets the boundary and
 * re-renders the child tree, and a "Go Home" link as a last resort.
 */
export class RouteErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // In production this is picked up by Sentry via its React integration
    console.error("[RouteErrorBoundary]", error, info.componentStack);
  }

  reset = () => this.setState({ hasError: false, error: null });

  render() {
    if (this.state.hasError) {
      if (this.props.fallback) return this.props.fallback;

      return (
        <div
          role="alert"
          className="flex flex-col items-center justify-center min-h-[60vh] gap-4 p-8 text-center"
        >
          <div className="text-5xl">⚠️</div>
          <h2 className="text-xl font-semibold text-gray-800 dark:text-gray-100">
            Something went wrong
          </h2>
          <p className="text-gray-500 dark:text-gray-400 max-w-md">
            {this.state.error?.message ?? "An unexpected error occurred."}
          </p>
          <div className="flex gap-3 mt-2">
            <button
              onClick={this.reset}
              className="px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 transition-colors"
            >
              Try Again
            </button>
            <a
              href="/dashboard"
              className="px-4 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 text-sm font-medium hover:bg-gray-50 dark:hover:bg-gray-800 focus:outline-none focus:ring-2 focus:ring-gray-400 focus:ring-offset-2 transition-colors"
            >
              Go Home
            </a>
          </div>
          <p className="text-xs text-gray-400 mt-4">
            If this keeps happening,{" "}
            <a
              href="mailto:support@studyforesight.com"
              className="underline hover:text-gray-600"
            >
              contact support
            </a>
            .
          </p>
        </div>
      );
    }

    return this.props.children;
  }
}
