/**
 * Generic loading skeleton shown while a lazy-loaded page chunk is fetching.
 * Mirrors the Layout structure (sidebar + content) so the transition is smooth.
 */
export function PageSkeleton() {
  return (
    <div className="flex h-screen bg-gray-50 dark:bg-gray-900 animate-pulse">
      {/* Sidebar placeholder */}
      <aside className="hidden md:flex flex-col w-64 bg-white dark:bg-gray-800 border-r border-gray-200 dark:border-gray-700 p-4 gap-4">
        <div className="h-8 w-32 rounded bg-gray-200 dark:bg-gray-700" />
        <div className="flex flex-col gap-3 mt-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-6 rounded bg-gray-200 dark:bg-gray-700" />
          ))}
        </div>
      </aside>

      {/* Main content placeholder */}
      <main className="flex-1 p-8 flex flex-col gap-6">
        {/* Header bar */}
        <div className="h-10 w-64 rounded bg-gray-200 dark:bg-gray-700" />

        {/* Content cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div
              key={i}
              className="h-40 rounded-xl bg-gray-200 dark:bg-gray-700"
            />
          ))}
        </div>
      </main>
    </div>
  );
}
