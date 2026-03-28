import { useRef, useState, useEffect, useMemo } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import type { Document, Flashcard, ChatSession } from '../types/index';
import { SupportModal } from './SupportModal';

interface LayoutProps {
  children: React.ReactNode;
}

const navItems = [
  { icon: 'dashboard', label: 'Dashboard', to: '/' },
  { icon: 'folder_open', label: 'Library', to: '/documents' },
  { icon: 'quiz', label: 'Flashcards', to: '/flashcards' },
  { icon: 'history', label: 'History', to: '/history' },
  { icon: 'settings', label: 'Settings', to: '/settings' },
  { icon: 'person', label: 'Account', to: '/account' },
];

function computeStreak(sessions: ChatSession[]): number {
  if (!sessions.length) return 0;
  const dates = new Set(
    sessions.map(s => (s.lastMessageAt || s.createdAt).split('T')[0])
  );
  // Try from today; if today has no session, try from yesterday (streak not broken yet)
  for (let startOffset = 0; startOffset <= 1; startOffset++) {
    const cur = new Date();
    cur.setDate(cur.getDate() - startOffset);
    let count = 0;
    for (let i = 0; i <= 365; i++) {
      if (dates.has(cur.toISOString().split('T')[0])) {
        count++;
        cur.setDate(cur.getDate() - 1);
      } else {
        break;
      }
    }
    if (count > 0) return count;
  }
  return 0;
}

// ── Notification panel ────────────────────────────────────────────────────────

function NotificationPanel({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [dueCards, setDueCards] = useState<Flashcard[]>([]);
  const [docs, setDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      api.getDueFlashcards(100),
      api.getDocuments(1, 10),
    ]).then(([cardsRes, docsRes]) => {
      if (cancelled) return;
      if (cardsRes.status === 'fulfilled') setDueCards(cardsRes.value);
      if (docsRes.status === 'fulfilled') setDocs(docsRes.value.documents);
      setLoading(false);
    });
    return () => { cancelled = true; };
  }, []);

  const processing = docs.filter(
    d => d.processingStatus === 'PROCESSING' || d.processingStatus === 'PENDING'
  );
  const hasItems = dueCards.length > 0 || processing.length > 0;

  return (
    <div className="absolute right-0 top-12 w-80 bg-white dark:bg-surface-container rounded-2xl shadow-2xl border border-slate-100 dark:border-surface-container-high z-50 overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-100 dark:border-surface-container-high flex justify-between items-center">
        <h3 className="font-semibold text-sm text-on-surface">Notifications</h3>
        {hasItems && (
          <span className="text-xs text-slate-400 font-inter">
            {dueCards.length + processing.length} item{dueCards.length + processing.length !== 1 ? 's' : ''}
          </span>
        )}
      </div>

      {loading ? (
        <div className="p-6 text-center text-sm text-slate-400 font-inter">Loading…</div>
      ) : !hasItems ? (
        <div className="p-8 text-center">
          <span className="material-symbols-outlined text-4xl text-slate-200 block mb-2">check_circle</span>
          <p className="text-sm font-semibold text-slate-500">You're all caught up!</p>
          <p className="text-xs text-slate-400 mt-1 font-inter">No pending reviews or documents.</p>
        </div>
      ) : (
        <div className="divide-y divide-slate-50 max-h-72 overflow-y-auto">
          {dueCards.length > 0 && (
            <button
              onClick={() => { navigate('/flashcards'); onClose(); }}
              className="w-full flex items-start gap-3 p-4 hover:bg-slate-50 transition-colors text-left"
            >
              <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="material-symbols-outlined text-primary text-[16px]">quiz</span>
              </div>
              <div>
                <p className="text-sm font-semibold text-on-surface">
                  {dueCards.length} flashcard{dueCards.length !== 1 ? 's' : ''} due for review
                </p>
                <p className="text-xs text-slate-400 mt-0.5 font-inter">Tap to start your spaced repetition session</p>
              </div>
            </button>
          )}
          {processing.map(doc => (
            <div key={doc.documentId} className="flex items-start gap-3 p-4">
              <div className="w-8 h-8 rounded-full bg-yellow-50 flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="material-symbols-outlined text-yellow-500 text-[16px]">hourglass_top</span>
              </div>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-on-surface truncate">{doc.title}</p>
                <p className="text-xs text-slate-400 mt-0.5 font-inter">Processing your document…</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Study streak / quick-actions panel ───────────────────────────────────────

function StudyStatsPanel({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    api.listChatSessions()
      .then(data => { if (!cancelled) setSessions(data); })
      .catch(() => {})
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  const streak = useMemo(() => computeStreak(sessions), [sessions]);

  return (
    <div className="absolute right-0 top-12 w-72 bg-white dark:bg-surface-container rounded-2xl shadow-2xl border border-slate-100 dark:border-surface-container-high z-50">
      <div className="p-5 border-b border-slate-100 dark:border-surface-container-high">
        <div className="flex items-center gap-3 mb-3">
          <div className="w-10 h-10 rounded-xl bg-amber-50 flex items-center justify-center flex-shrink-0">
            <span className="material-symbols-outlined text-amber-500 text-[22px]">local_fire_department</span>
          </div>
          <div>
            {loading ? (
              <div className="h-7 w-14 bg-slate-100 rounded-lg animate-pulse" />
            ) : (
              <p className="text-2xl font-bold text-on-surface leading-none">
                {streak}{' '}
                <span className="text-sm font-medium text-slate-500">
                  day{streak !== 1 ? 's' : ''}
                </span>
              </p>
            )}
            <p className="text-xs text-slate-500 mt-0.5 font-inter">Study Streak</p>
          </div>
        </div>
        <p className="text-xs text-slate-400 leading-relaxed font-inter">
          {streak === 0
            ? 'Start a session today to begin your streak!'
            : streak < 3
            ? `${streak} day${streak !== 1 ? 's' : ''} and counting — keep it up!`
            : `${streak} days strong — you're on a roll!`}
        </p>
      </div>
      <div className="p-4 space-y-2">
        <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3 font-inter">Quick Actions</p>
        <button
          onClick={() => { navigate('/study'); onClose(); }}
          className="w-full flex items-center gap-3 px-4 py-3 bg-primary text-on-primary rounded-xl text-sm font-bold hover:opacity-90 transition-all"
        >
          <span className="material-symbols-outlined text-[18px]">psychology</span>
          Start Study Session
        </button>
        <button
          onClick={() => { navigate('/flashcards'); onClose(); }}
          className="w-full flex items-center gap-3 px-4 py-3 bg-slate-100 text-slate-700 rounded-xl text-sm font-medium hover:bg-slate-200 transition-all"
        >
          <span className="material-symbols-outlined text-[18px]">quiz</span>
          Review Flashcards
        </button>
      </div>
    </div>
  );
}

// ── Main Layout ───────────────────────────────────────────────────────────────

export const Layout: React.FC<LayoutProps> = ({ children }) => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [showNotifications, setShowNotifications] = useState(false);
  const [showStats, setShowStats] = useState(false);
  const [showAvatarMenu, setShowAvatarMenu] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showSupport, setShowSupport] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const notifRef = useRef<HTMLDivElement>(null);
  const statsRef = useRef<HTMLDivElement>(null);
  const avatarRef = useRef<HTMLDivElement>(null);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const handleUpgrade = () => {
    navigate('/account');
  };

  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && searchQuery.trim()) {
      navigate(`/documents?q=${encodeURIComponent(searchQuery.trim())}`);
      setSearchQuery('');
    }
  };

  // Close dropdowns on outside click
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setShowNotifications(false);
      }
      if (statsRef.current && !statsRef.current.contains(e.target as Node)) {
        setShowStats(false);
      }
      if (avatarRef.current && !avatarRef.current.contains(e.target as Node)) {
        setShowAvatarMenu(false);
      }
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const isActive = (to: string) => {
    if (to === '/') return location.pathname === '/';
    return location.pathname.startsWith(to);
  };

  const tier = (user?.publicMetadata as { subscription_tier?: string })?.subscription_tier ?? 'Free';
  const tierLabel = tier.charAt(0).toUpperCase() + tier.slice(1).toLowerCase() + ' Plan';
  const isPro = tier.toUpperCase() !== 'FREE';

  return (
    <div className="min-h-screen bg-surface text-on-surface font-manrope">

      {/* ── Sidebar ── */}
      {/* Backdrop for mobile sidebar */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/40 z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <nav className={`fixed left-0 top-0 h-screen w-64 flex flex-col py-8 px-4 bg-slate-50 dark:bg-surface-container-low z-50 transition-transform duration-200 lg:translate-x-0 ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}`}>

        {/* Brand */}
        <div className="mb-10 px-2">
          <Link to="/" className="flex items-center gap-2.5 group">
            <div className="w-8 h-8 rounded-xl bg-primary flex items-center justify-center flex-shrink-0 shadow-sm group-hover:opacity-90 transition-opacity">
              <span className="material-symbols-outlined text-on-primary text-[18px]">school</span>
            </div>
            <div>
              <h1 className="text-sm font-bold tracking-tight text-on-surface font-manrope leading-tight">
                AI Study Platform
              </h1>
              <p className="text-[10px] font-medium text-on-surface-variant font-inter leading-tight">{tierLabel}</p>
            </div>
          </Link>
        </div>

        {/* Nav links */}
        <div className="flex flex-col space-y-1 flex-grow">
          {navItems.map(({ icon, label, to }) => {
            const active = isActive(to);
            return (
              <Link
                key={label}
                to={to}
                onClick={() => setSidebarOpen(false)}
                className={`flex items-center space-x-3 px-4 py-3 rounded-xl transition-all duration-150 text-sm active:scale-[0.98] ${
                  active
                    ? 'text-primary font-bold bg-primary/10 dark:bg-primary/15'
                    : 'text-slate-500 dark:text-slate-400 font-medium hover:text-on-surface hover:bg-surface-container dark:hover:bg-surface-container'
                }`}
              >
                <span className="material-symbols-outlined text-[20px]">{icon}</span>
                <span>{label}</span>
              </Link>
            );
          })}
        </div>

        {/* Bottom */}
        <div className="mt-auto border-t border-slate-200 dark:border-surface-container-high pt-6 space-y-2">
          {!isPro && (
            <button
              onClick={handleUpgrade}
              className="w-full mb-2 bg-primary text-on-primary rounded-xl py-3 px-4 text-sm font-bold hover:opacity-90 transition-all"
            >
              Upgrade to Pro
            </button>
          )}
          <button
            onClick={handleLogout}
            className="flex items-center space-x-3 px-4 py-3 rounded-lg w-full text-slate-500 dark:text-slate-400 font-medium hover:text-primary hover:bg-slate-100 dark:hover:bg-surface-container transition-all text-sm"
          >
            <span className="material-symbols-outlined text-[20px]">logout</span>
            <span>Sign Out</span>
          </button>
          <button
            onClick={() => setShowSupport(true)}
            className="flex items-center space-x-3 px-4 py-3 rounded-lg w-full text-slate-500 dark:text-slate-400 font-medium hover:text-primary hover:bg-slate-100 dark:hover:bg-surface-container transition-all text-sm"
          >
            <span className="material-symbols-outlined text-[20px]">help</span>
            <span>Support</span>
          </button>
        </div>
      </nav>

      {/* ── Top Header ── */}
      <header
        className="fixed top-0 left-0 right-0 lg:left-64 z-40 flex justify-between items-center px-4 lg:px-10 py-4 bg-white/80 dark:bg-surface-container/90 backdrop-blur-xl shadow-sm"
      >
        {/* Hamburger — mobile only */}
        <button
          className="lg:hidden p-2 text-slate-500 hover:text-primary rounded-lg mr-2 flex-shrink-0"
          onClick={() => setSidebarOpen(p => !p)}
          aria-label="Toggle navigation"
        >
          <span className="material-symbols-outlined text-[24px]">
            {sidebarOpen ? 'close' : 'menu'}
          </span>
        </button>

        {/* Search — reduced width so mode links don't crowd it */}
        <div className="flex items-center flex-1 max-w-xs">
          <div className="relative w-full">
            <span className="absolute inset-y-0 left-0 flex items-center pl-3 text-slate-400">
              <span className="material-symbols-outlined text-[18px]">search</span>
            </span>
            <input
              id="library-search"
              name="library-search"
              className="block w-full pl-10 pr-3 py-2 border-0 bg-surface-container-low rounded-lg focus:ring-1 focus:ring-primary/20 text-sm font-inter transition-all placeholder:text-slate-400 outline-none"
              placeholder="Search Library..."
              type="search"
              autoComplete="off"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              onKeyDown={handleSearchKeyDown}
            />
          </div>
        </div>

        {/* Mode links + actions */}
        <div className="flex items-center gap-8 ml-10">
          {!location.pathname.startsWith('/study') && (
            <>
              <nav className="flex gap-5 text-sm font-medium font-inter">
                {(['Socratic', 'Direct', 'Recall', 'Generate'] as const).map(mode => (
                  <Link
                    key={mode}
                    to={`/study?mode=${mode.toLowerCase()}`}
                    className="text-slate-400 hover:text-primary transition-all"
                  >
                    {mode}
                  </Link>
                ))}
              </nav>

              <div className="h-5 w-px bg-slate-200" />
            </>
          )}

          <div className="flex items-center gap-3">
            {/* Bell — notifications */}
            <div ref={notifRef} className="relative">
              <button
                onClick={() => { setShowNotifications(p => !p); setShowStats(false); }}
                className="p-2 text-slate-500 hover:text-primary transition-all rounded-full hover:bg-slate-100"
                aria-label="Notifications"
              >
                <span className="material-symbols-outlined text-[22px]">notifications</span>
              </button>
              {showNotifications && (
                <NotificationPanel onClose={() => setShowNotifications(false)} />
              )}
            </div>

            {/* Bolt — study streak & quick actions */}
            <div ref={statsRef} className="relative">
              <button
                onClick={() => { setShowStats(p => !p); setShowNotifications(false); }}
                className="p-2 text-slate-500 hover:text-amber-500 transition-all rounded-full hover:bg-amber-50"
                aria-label="Study streak"
              >
                <span className="material-symbols-outlined text-[22px]">bolt</span>
              </button>
              {showStats && (
                <StudyStatsPanel onClose={() => setShowStats(false)} />
              )}
            </div>

            <Link
              to="/documents"
              className="flex items-center gap-1.5 bg-primary text-on-primary px-4 py-2 rounded-xl text-sm font-bold hover:opacity-90 transition-all active:scale-[0.98]"
            >
              <span className="material-symbols-outlined text-[16px]">upload_file</span>
              New Upload
            </Link>

            {/* Avatar + dropdown */}
            <div ref={avatarRef} className="relative">
              <button
                onClick={() => setShowAvatarMenu(p => !p)}
                className="w-9 h-9 rounded-full overflow-hidden bg-surface-container border-2 border-white shadow-sm flex-shrink-0 focus:outline-none focus:ring-2 focus:ring-primary/40"
                aria-label="User menu"
                aria-expanded={showAvatarMenu}
              >
                {user?.imageUrl ? (
                  <img
                    src={user.imageUrl}
                    alt={user.firstName ?? 'User'}
                    className="w-full h-full object-cover"
                  />
                ) : (
                  <div className="w-full h-full bg-primary flex items-center justify-center text-on-primary text-sm font-bold">
                    {user?.firstName?.[0] ?? 'U'}
                  </div>
                )}
              </button>
              {showAvatarMenu && (
                <div className="absolute right-0 top-11 w-48 bg-white dark:bg-surface-container rounded-xl shadow-2xl border border-slate-100 dark:border-surface-container-high py-1 z-50">
                  <div className="px-4 py-2 border-b border-slate-100 dark:border-surface-container-high">
                    <p className="text-xs font-semibold text-on-surface truncate">
                      {user?.firstName} {user?.lastName}
                    </p>
                    <p className="text-xs text-slate-400 font-inter truncate">
                      {user?.primaryEmailAddress?.emailAddress}
                    </p>
                  </div>
                  <Link
                    to="/account"
                    onClick={() => setShowAvatarMenu(false)}
                    className="flex items-center gap-2 px-4 py-2 text-sm text-on-surface hover:bg-slate-50 dark:hover:bg-surface-container-high transition-colors"
                  >
                    <span className="material-symbols-outlined text-[16px]">person</span>
                    Account
                  </Link>
                  <Link
                    to="/settings"
                    onClick={() => setShowAvatarMenu(false)}
                    className="flex items-center gap-2 px-4 py-2 text-sm text-on-surface hover:bg-slate-50 dark:hover:bg-surface-container-high transition-colors"
                  >
                    <span className="material-symbols-outlined text-[16px]">settings</span>
                    Settings
                  </Link>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* ── Main Content ── */}
      <main className="pt-24 pb-12 px-4 lg:px-10 bg-surface min-h-screen lg:ml-64">
        {children}
      </main>

      {showSupport && <SupportModal onClose={() => setShowSupport(false)} />}

      {/* ── Study Mode FAB — hidden on /study ── */}
      {!location.pathname.startsWith('/study') && (
        <div className="fixed bottom-8 right-8 z-50">
          <Link
            to="/study"
            className="flex items-center gap-2.5 bg-tertiary text-on-tertiary pl-4 pr-5 py-3.5 rounded-2xl shadow-xl hover:shadow-2xl hover:opacity-95 hover:scale-[1.02] transition-all duration-200"
          >
            <div className="w-6 h-6 rounded-lg bg-white/20 flex items-center justify-center">
              <span className="material-symbols-outlined text-[16px]">add</span>
            </div>
            <span className="font-bold text-sm">Study</span>
          </Link>
        </div>
      )}
    </div>
  );
};
