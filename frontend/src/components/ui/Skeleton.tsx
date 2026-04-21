interface SkeletonProps {
  /** Width Tailwind class, e.g. "w-32" or "w-full" */
  width?: string;
  /** Height Tailwind class, e.g. "h-4" */
  height?: string;
  /** Use "circle" for avatar-style skeletons */
  variant?: "line" | "circle" | "card";
  className?: string;
}

/**
 * Configurable skeleton loader.
 *
 * Usage examples:
 *   <Skeleton width="w-48" height="h-4" />         // single text line
 *   <Skeleton variant="circle" width="w-10" height="h-10" />  // avatar
 *   <Skeleton variant="card" />                    // content card placeholder
 */
export function Skeleton({
  width = "w-full",
  height = "h-4",
  variant = "line",
  className = "",
}: SkeletonProps) {
  if (variant === "card") {
    return (
      <div
        className={`animate-pulse rounded-xl bg-gray-200 dark:bg-gray-700 h-40 w-full ${className}`}
        aria-hidden="true"
      />
    );
  }

  return (
    <div
      className={[
        "animate-pulse bg-gray-200 dark:bg-gray-700",
        variant === "circle" ? "rounded-full" : "rounded",
        width,
        height,
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      aria-hidden="true"
    />
  );
}

/** Convenience: renders N skeleton lines simulating a text paragraph. */
export function SkeletonParagraph({ lines = 3 }: { lines?: number }) {
  return (
    <div className="flex flex-col gap-2" aria-hidden="true">
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} width={i === lines - 1 ? "w-3/4" : "w-full"} />
      ))}
    </div>
  );
}
