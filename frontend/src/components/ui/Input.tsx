import { forwardRef, type InputHTMLAttributes, type ReactNode } from "react";

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  hint?: string;
  /** Icon rendered inside the left edge of the input */
  leftIcon?: ReactNode;
}

/**
 * Labelled text input with error state, hint text, and ARIA bindings.
 *
 * Error messages are linked via `aria-describedby` so screen readers
 * announce them when the field receives focus.  The field gets
 * `aria-invalid="true"` when an error is present.
 */
export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ label, error, hint, leftIcon, id, className = "", ...rest }, ref) => {
    const fieldId = id ?? `input-${Math.random().toString(36).slice(2)}`;
    const errorId = `${fieldId}-error`;
    const hintId = `${fieldId}-hint`;
    const describedBy = [error ? errorId : "", hint ? hintId : ""]
      .filter(Boolean)
      .join(" ");

    return (
      <div className="flex flex-col gap-1">
        {label && (
          <label
            htmlFor={fieldId}
            className="text-sm font-medium text-gray-700 dark:text-gray-300"
          >
            {label}
          </label>
        )}

        <div className="relative">
          {leftIcon && (
            <span
              className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-gray-400"
              aria-hidden="true"
            >
              {leftIcon}
            </span>
          )}
          <input
            ref={ref}
            id={fieldId}
            aria-invalid={error ? "true" : undefined}
            aria-describedby={describedBy || undefined}
            className={[
              "block w-full rounded-lg border px-3 py-2 text-sm shadow-sm",
              "placeholder-gray-400 dark:placeholder-gray-500",
              "bg-white dark:bg-gray-800",
              "text-gray-900 dark:text-gray-100",
              "focus:outline-none focus:ring-2 focus:ring-offset-0",
              leftIcon ? "pl-9" : "",
              error
                ? "border-red-400 focus:border-red-400 focus:ring-red-400"
                : "border-gray-300 dark:border-gray-600 focus:border-indigo-500 focus:ring-indigo-500",
              className,
            ]
              .filter(Boolean)
              .join(" ")}
            {...rest}
          />
        </div>

        {hint && !error && (
          <p id={hintId} className="text-xs text-gray-500 dark:text-gray-400">
            {hint}
          </p>
        )}
        {error && (
          <p
            id={errorId}
            role="alert"
            className="text-xs text-red-600 dark:text-red-400"
          >
            {error}
          </p>
        )}
      </div>
    );
  }
);

Input.displayName = "Input";
