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
  { icon: 'grid_view',    label: 'Dashboard', to: '/' },
  { icon: 'folder_open',  label: 'Library',   to: '/documents' },
  { icon: 'quiz',         label: 'Flashcards',to: '/flashcards' },
  { icon: 'chat_bubble',  label: 'Study',     to: '/study' },
  { icon: 'history',      label: 'History',   to: '/history' },
];

function computeStreak(sessions: ChatSession[]): number {
  if (!sessions.length) return 0;
  const dates = new Set(
    sessions.map(s => (s.lastMessageAt || s.createdAt).split('T')[0])
  );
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

// ── Notification panel ─────────────────────────────────────────────────────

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
    <div className="absolute right-0 top-11 w-80 bg-surface-container-low border border-outline-variant rounded-xl shadow-2xl z-50 overflow-hidden">
      <div className="px-4 py-3 border-b border-outline-variant flex justify-between items-center">
        <h3 className="text-sm font-semibold text-on-surface">Notifications</h3>
        {hasItems && (
          <span className="text-xs text-on-surface-variant">
            {dueCards.length + processing.length} pending
          </span>
        )}
      </div>
      {loading ? (
        <div className="p-5 space-y-3">
          {[1, 2].map(i => <div key={i} className="skeleton h-12 w-full" />)}
        </div>
      ) : !hasItems ? (
        <div className="p-8 text-center">
          <span className="material-symbols-outlined text-3xl text-on-surface-variant/30 block mb-2">check_circle</span>
          <p className="text-sm font-medium text-on-surface">All caught up</p>
          <p className="text-xs text-on-surface-variant mt-1">No pending reviews or documents.</p>
        </div>
      ) : (
        <div className="divide-y divide-outline-variant max-h-72 overflow-y-auto">
          {dueCards.length > 0 && (
            <button
              onClick={() => { navigate('/flashcards'); onClose(); }}
              className="w-full flex items-start gap-3 p-4 hover:bg-surface-container transition-colors text-left"
            >
              <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="material-symbols-outlined text-primary text-[16px]">quiz</span>
              </div>
              <div>
                <p className="text-sm font-medium text-on-surface">
                  {dueCards.length} card{dueCards.length !== 1 ? 's' : ''} due for review
                </p>
                <p className="text-xs text-on-surface-variant mt-0.5">Start your spaced repetition session</p>
              </div>
            </button>
          )}
          {processing.map(doc => (
            <div key={doc.documentId} className="flex items-start gap-3 p-4">
              <div className="w-8 h-8 rounded-lg bg-surface-container-high flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="material-symbols-outlined text-on-surface-variant text-[16px]">hourglass_top</span>
              </div>
              <div className="min-w-0">
                <p className="text-sm font-medium text-on-surface truncate">{doc.title}</p>
                <p className="text-xs text-on-surface-variant mt-0.5">Processing…</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Study streak panel ─────────────────────────────────────────────────────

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
    <div className="absolute right-0 top-11 w-64 bg-surface-container-low border border-outline-variant rounded-xl shadow-2xl z-50 overflow-hidden">
      <div className="p-4 border-b border-outline-variant">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-surface-container-high flex items-center justify-center flex-shrink-0">
            <span className="material-symbols-outlined text-[20px]" style={{ color: '#f59e0b' }}>local_fire_department</span>
          </div>
          <div>
            {loading ? (
              <div className="skeleton h-6 w-12 mb-1" />
            ) : (
              <p className="text-lg font-bold text-on-surface leading-none">
                {streak} <span className="text-sm font-normal text-on-surface-variant">day{streak !== 1 ? 's' : ''}</span>
              </p>
            )}
            <p className="text-xs text-on-surface-variant">Study streak</p>
          </div>
        </div>
      </div>
      <div className="p-3 space-y-2">
        <button
          onClick={() => { navigate('/study'); onClose(); }}
          className="w-full flex items-center gap-2.5 px-3 py-2.5 bg-primary text-on-primary rounded-lg text-sm font-medium hover:opacity-90 transition-opacity"
        >
          <span className="material-symbols-outlined text-[17px]">psychology</span>
          Start Study Session
        </button>
        <button
          onClick={() => { navigate('/flashcards'); onClose(); }}
          className="w-full flex items-center gap-2.5 px-3 py-2.5 bg-surface-container text-on-surface rounded-lg text-sm font-medium hover:bg-surface-container-high transition-colors"
        >
          <span className="material-symbols-outlined text-[17px]">quiz</span>
          Review Flashcards
        </button>
      </div>
    </div>
  );
}

// ── Main Layout ────────────────────────────────────────────────────────────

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
  const [scrolled, setScrolled] = useState(false);

  const notifRef = useRef<HTMLDivElement>(null);
  const statsRef = useRef<HTMLDivElement>(null);
  const avatarRef = useRef<HTMLDivElement>(null);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && searchQuery.trim()) {
      navigate(`/documents?q=${encodeURIComponent(searchQuery.trim())}`);
      setSearchQuery('');
    }
  };

  // Header border appears on scroll
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Close dropdowns on outside click
  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) setShowNotifications(false);
      if (statsRef.current && !statsRef.current.contains(e.target as Node)) setShowStats(false);
      if (avatarRef.current && !avatarRef.current.contains(e.target as Node)) setShowAvatarMenu(false);
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const isActive = (to: string) => {
    if (to === '/') return location.pathname === '/';
    return location.pathname.startsWith(to);
  };

  return (
    <div className="min-h-screen bg-background text-on-surface" style={{ fontFamily: '"Inter", system-ui, sans-serif' }}>

      {/* ── Mobile sidebar backdrop ─────────────────────────────────────── */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 backdrop-blur-sm z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* ── Sidebar ────────────────────────────────────────────────────── */}
      <nav
        className={`
          fixed left-0 top-0 h-screen w-56 flex flex-col
          bg-surface-container-low
          border-r border-outline-variant
          z-50 transition-transform duration-200
          lg:translate-x-0
          ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}
        `}
      >
        {/* Brand */}
        <div className="h-14 flex items-center px-5 border-b border-outline-variant flex-shrink-0">
          <Link to="/" className="flex items-center gap-2.5 group" onClick={() => setSidebarOpen(false)}>
            <div className="w-7 h-7 rounded-lg bg-primary flex items-center justify-center flex-shrink-0">
              <span className="material-symbols-outlined text-on-primary text-[16px]" style={{ fontVariationSettings: "'FILL' 1" }}>school</span>
            </div>
            <span className="text-sm font-semibold text-on-surface tracking-tight">Kiro</span>
          </Link>
        </div>

        {/* Nav links */}
        <div className="flex-1 overflow-y-auto py-3 px-2">
          <div className="space-y-0.5">
            {navItems.map(({ icon, label, to }) => {
              const active = isActive(to);
              return (
                <Link
                  key={label}
                  to={to}
                  onClick={() => setSidebarOpen(false)}
                  className={`
                    flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors duration-100
                    ${active
                      ? 'bg-primary/10 text-primary font-semibold'
                      : 'text-on-surface-variant hover:text-on-surface hover:bg-surface-container'
                    }
                  `}
                >
                  <span
                    className="material-symbols-outlined text-[18px] flex-shrink-0"
                    style={{ fontVariationSettings: active ? "'FILL' 1" : "'FILL' 0" }}
                  >
                    {icon}
                  </span>
                  <span>{label}</span>
                </Link>
              );
            })}
          </div>

          {/* Divider + secondary nav */}
          <div className="mt-3 pt-3 border-t border-outline-variant space-y-0.5">
            <Link
              to="/settings"
              onClick={() => setSidebarOpen(false)}
              className={`
                flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors duration-100
                ${isActive('/settings')
                  ? 'bg-primary/10 text-primary font-semibold'
                  : 'text-on-surface-variant hover:text-on-surface hover:bg-surface-container'
                }
              `}
            >
              <span
                className="material-symbols-outlined text-[18px] flex-shrink-0"
                style={{ fontVariationSettings: isActive('/settings') ? "'FILL' 1" : "'FILL' 0" }}
              >
                settings
              </span>
              <span>Settings</span>
            </Link>
            <Link
              to="/account"
              onClick={() => setSidebarOpen(false)}
              className={`
                flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors duration-100
                ${isActive('/account')
                  ? 'bg-primary/10 text-primary font-semibold'
                  : 'text-on-surface-variant hover:text-on-surface hover:bg-surface-container'
                }
              `}
            >
              <span
                className="material-symbols-outlined text-[18px] flex-shrink-0"
                style={{ fontVariationSettings: isActive('/account') ? "'FILL' 1" : "'FILL' 0" }}
              >
                person
              </span>
              <span>Account</span>
            </Link>
          </div>
        </div>

        {/* Bottom */}
        <div className="border-t border-outline-variant p-2 flex-shrink-0 space-y-0.5">
          <button
            onClick={() => setShowSupport(true)}
            className="flex items-center gap-2.5 px-3 py-2 rounded-lg w-full text-sm text-on-surface-variant hover:text-on-surface hover:bg-surface-container transition-colors"
          >
            <span className="material-symbols-outlined text-[18px]">help_outline</span>
            <span>Support</span>
          </button>
          <button
            onClick={handleLogout}
            className="flex items-center gap-2.5 px-3 py-2 rounded-lg w-full text-sm text-on-surface-variant hover:text-error hover:bg-error/5 transition-colors"
          >
            <span className="material-symbols-outlined text-[18px]">logout</span>
            <span>Sign out</span>
          </button>
        </div>
      </nav>

      {/* ── Top Header ─────────────────────────────────────────────────── */}
      <header
        className={`
          fixed top-0 left-0 right-0 lg:left-56 z-40 h-14
          flex items-center justify-between px-4 lg:px-6
          bg-background/90 backdrop-blur-xl
          transition-[border-color] duration-150
          ${scrolled ? 'border-b border-outline-variant' : 'border-b border-transparent'}
        `}
      >
        {/* Left: hamburger + search */}
        <div className="flex items-center gap-3 flex-1 max-w-sm">
          <button
            className="lg:hidden p-1.5 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors flex-shrink-0"
            onClick={() => setSidebarOpen(p => !p)}
            aria-label="Toggle navigation"
          >
            <span className="material-symbols-outlined text-[22px]">
              {sidebarOpen ? 'close' : 'menu'}
            </span>
          </button>

          <div className="relative flex-1">
            <span className="absolute inset-y-0 left-0 flex items-center pl-2.5 pointer-events-none">
              <span className="material-symbols-outlined text-[16px] text-on-surface-variant">search</span>
            </span>
            <input
              id="library-search"
              name="library-search"
              type="search"
              autoComplete="off"
              placeholder="Search library…"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
              onKeyDown={handleSearchKeyDown}
              className="
                w-full h-8 pl-8 pr-3 text-sm
                bg-surface-container border border-outline-variant rounded-lg
                text-on-surface placeholder:text-on-surface-variant
                focus:outline-none focus:ring-1 focus:ring-primary/50 focus:border-primary/50
                transition-[border-color,box-shadow] duration-150
              "
            />
          </div>
        </div>

        {/* Right: actions */}
        <div className="flex items-center gap-1">
          {/* Bell */}
          <div ref={notifRef} className="relative">
            <button
              onClick={() => { setShowNotifications(p => !p); setShowStats(false); }}
              className="p-1.5 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors"
              aria-label="Notifications"
            >
              <span className="material-symbols-outlined text-[20px]">notifications</span>
            </button>
            {showNotifications && <NotificationPanel onClose={() => setShowNotifications(false)} />}
          </div>

          {/* Streak bolt */}
          <div ref={statsRef} className="relative">
            <button
              onClick={() => { setShowStats(p => !p); setShowNotifications(false); }}
              className="p-1.5 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors"
              aria-label="Study streak"
            >
              <span className="material-symbols-outlined text-[20px]">bolt</span>
            </button>
            {showStats && <StudyStatsPanel onClose={() => setShowStats(false)} />}
          </div>

          {/* Divider */}
          <div className="w-px h-5 bg-outline-variant mx-1" />

          {/* Upload CTA */}
          <Link
            to="/documents"
            className="
              flex items-center gap-1.5 h-8 px-3
              bg-primary text-on-primary
              rounded-lg text-sm font-medium
              hover:opacity-90 active:scale-[0.97]
              transition-[opacity,transform] duration-100
            "
          >
            <span className="material-symbols-outlined text-[15px]">upload_file</span>
            <span className="hidden sm:inline">Upload</span>
          </Link>

          {/* Avatar + dropdown */}
          <div ref={avatarRef} className="relative ml-1">
            <button
              onClick={() => setShowAvatarMenu(p => !p)}
              className="w-8 h-8 rounded-full overflow-hidden ring-2 ring-outline-variant hover:ring-primary/40 transition-[box-shadow] flex-shrink-0"
              aria-label="User menu"
              aria-expanded={showAvatarMenu}
            >
              {user?.imageUrl ? (
                <img src={user.imageUrl} alt={user.firstName ?? 'User'} className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full bg-primary flex items-center justify-center text-on-primary text-xs font-bold">
                  {user?.firstName?.[0] ?? 'U'}
                </div>
              )}
            </button>

            {showAvatarMenu && (
              <div className="absolute right-0 top-10 w-52 bg-surface-container-low border border-outline-variant rounded-xl shadow-2xl py-1 z-50">
                <div className="px-4 py-2.5 border-b border-outline-variant">
                  <p className="text-sm font-semibold text-on-surface truncate">
                    {user?.firstName} {user?.lastName}
                  </p>
                  <p className="text-xs text-on-surface-variant truncate mt-0.5">
                    {user?.primaryEmailAddress?.emailAddress}
                  </p>
                </div>
                <div className="py-1">
                  <Link
                    to="/account"
                    onClick={() => setShowAvatarMenu(false)}
                    className="flex items-center gap-2.5 px-4 py-2 text-sm text-on-surface hover:bg-surface-container transition-colors"
                  >
                    <span className="material-symbols-outlined text-[16px] text-on-surface-variant">person</span>
                    Account
                  </Link>
                  <Link
                    to="/settings"
                    onClick={() => setShowAvatarMenu(false)}
                    className="flex items-center gap-2.5 px-4 py-2 text-sm text-on-surface hover:bg-surface-container transition-colors"
                  >
                    <span className="material-symbols-outlined text-[16px] text-on-surface-variant">settings</span>
                    Settings
                  </Link>
                  <div className="border-t border-outline-variant my-1" />
                  <button
                    onClick={handleLogout}
                    className="flex items-center gap-2.5 px-4 py-2 text-sm text-error hover:bg-error/5 transition-colors w-full text-left"
                  >
                    <span className="material-symbols-outlined text-[16px]">logout</span>
                    Sign out
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* ── Main Content ────────────────────────────────────────────────── */}
      <main className="pt-14 pb-16 px-4 lg:px-8 lg:ml-56 min-h-screen">
        <div className="max-w-7xl mx-auto py-8 animate-fade-up">
          {children}
        </div>
      </main>

      {showSupport && <SupportModal onClose={() => setShowSupport(false)} />}
    </div>
  );
};
