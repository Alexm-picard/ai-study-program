import { useEffect, useState, useCallback } from "react";

type ToastVariant = "success" | "error" | "info" | "warning";

interface Toast {
  id: string;
  message: string;
  variant: ToastVariant;
}

// ---------------------------------------------------------------------------
// Simple event bus so toasts can be triggered from anywhere without prop-drilling
// ---------------------------------------------------------------------------
type ToastListener = (toast: Toast) => void;
const listeners: Set<ToastListener> = new Set();

function emit(toast: Toast) {
  listeners.forEach((fn) => fn(toast));
}

/** Show a toast notification from any component or utility function. */
export const toast = {
  success: (message: string) =>
    emit({ id: crypto.randomUUID(), message, variant: "success" }),
  error: (message: string) =>
    emit({ id: crypto.randomUUID(), message, variant: "error" }),
  info: (message: string) =>
    emit({ id: crypto.randomUUID(), message, variant: "info" }),
  warning: (message: string) =>
    emit({ id: crypto.randomUUID(), message, variant: "warning" }),
};

// ---------------------------------------------------------------------------
// Visual styles per variant
// ---------------------------------------------------------------------------
const variantStyles: Record<ToastVariant, { bg: string; icon: string }> = {
  success: {
    bg: "bg-green-50 border-green-300 text-green-800 dark:bg-green-900/40 dark:border-green-700 dark:text-green-200",
    icon: "✓",
  },
  error: {
    bg: "bg-red-50 border-red-300 text-red-800 dark:bg-red-900/40 dark:border-red-700 dark:text-red-200",
    icon: "✕",
  },
  info: {
    bg: "bg-blue-50 border-blue-300 text-blue-800 dark:bg-blue-900/40 dark:border-blue-700 dark:text-blue-200",
    icon: "ℹ",
  },
  warning: {
    bg: "bg-yellow-50 border-yellow-300 text-yellow-800 dark:bg-yellow-900/40 dark:border-yellow-700 dark:text-yellow-200",
    icon: "⚠",
  },
};

const AUTO_DISMISS_MS = 5000;

/**
 * Toast container — place once near the root of the app.
 *
 * Toasts are triggered via the `toast` helper:
 *   import { toast } from './ui/Toast';
 *   toast.success('Document uploaded!');
 */
export function ToastContainer() {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  useEffect(() => {
    const handler: ToastListener = (t) => {
      setToasts((prev) => [...prev, t]);
      setTimeout(() => dismiss(t.id), AUTO_DISMISS_MS);
    };
    listeners.add(handler);
    return () => {
      listeners.delete(handler);
    };
  }, [dismiss]);

  if (!toasts.length) return null;

  return (
    <div
      aria-live="polite"
      aria-atomic="false"
      className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2 max-w-sm"
    >
      {toasts.map((t) => {
        const { bg, icon } = variantStyles[t.variant];
        return (
          <div
            key={t.id}
            role="alert"
            className={[
              "flex items-start gap-3 rounded-xl border px-4 py-3 shadow-lg",
              "text-sm font-medium",
              "animate-fade-in-up",
              bg,
            ].join(" ")}
          >
            <span className="shrink-0 font-bold" aria-hidden="true">
              {icon}
            </span>
            <span className="flex-1">{t.message}</span>
            <button
              onClick={() => dismiss(t.id)}
              aria-label="Dismiss notification"
              className="shrink-0 opacity-60 hover:opacity-100 transition-opacity focus:outline-none focus-visible:ring-2 focus-visible:ring-current rounded"
            >
              ✕
            </button>
          </div>
        );
      })}
    </div>
  );
}
