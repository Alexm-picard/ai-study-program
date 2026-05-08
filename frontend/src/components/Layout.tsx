import { useRef, useState, useEffect } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { AvatarMenu, type AvatarMenuUser } from './AvatarMenu';
import { NotificationPanel } from './NotificationPanel';
import { Sidebar } from './Sidebar';
import { StudyStatsPanel } from './StudyStatsPanel';
import { SupportModal } from './SupportModal';

interface LayoutProps {
  children: React.ReactNode;
}

const navItems = [
  { icon: 'grid_view', label: 'Dashboard', to: '/dashboard' },
  { icon: 'folder_open', label: 'Library', to: '/documents' },
  { icon: 'edit_note', label: 'StudyDocs', to: '/docs' },
  { icon: 'quiz', label: 'Flashcards', to: '/flashcards' },
  { icon: 'chat_bubble', label: 'Study', to: '/study' },
  { icon: 'groups', label: 'Study Pack', to: '/study-pack' },
  { icon: 'history', label: 'History', to: '/history' },
];

// ── Retro notebook background style objects ────────────────────────────────

const notebookBgStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-cream)',
  backgroundImage: [
    'repeating-linear-gradient(to bottom, transparent 0px, transparent 31px, var(--retro-rule-line) 31px, var(--retro-rule-line) 32px)',
    'linear-gradient(to right, transparent 51px, var(--retro-rule-margin) 51px, var(--retro-rule-margin) 52px, transparent 52px)',
  ].join(', '),
};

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
      if (notifRef.current && !notifRef.current.contains(e.target as Node))
        setShowNotifications(false);
      if (statsRef.current && !statsRef.current.contains(e.target as Node)) setShowStats(false);
      if (avatarRef.current && !avatarRef.current.contains(e.target as Node))
        setShowAvatarMenu(false);
    }
    document.addEventListener('mousedown', handleClick);
    return () => document.removeEventListener('mousedown', handleClick);
  }, []);

  const isActive = (to: string) => {
    if (to === '/dashboard') return location.pathname === '/dashboard';
    if (to === '/study')
      return location.pathname === '/study' || location.pathname.startsWith('/study/');
    if (to === '/docs')
      return location.pathname === '/docs' || location.pathname.startsWith('/docs/');
    return location.pathname.startsWith(to);
  };

  const initials = (user?.firstName?.[0] ?? '') + (user?.lastName?.[0] ?? '') || 'U';

  return (
    <div className="min-h-screen text-on-surface" style={notebookBgStyle}>
      {/* ── Mobile sidebar backdrop ─────────────────────────────────────── */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/40 backdrop-blur-sm z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <Sidebar
        open={sidebarOpen}
        navItems={navItems}
        isActive={isActive}
        onClose={() => setSidebarOpen(false)}
        onShowSupport={() => setShowSupport(true)}
        onLogout={handleLogout}
      />

      {/* ── Top Header ─────────────────────────────────────────────────── */}
      <header
        className="fixed top-0 left-0 right-0 lg:left-60 z-40 h-14 flex items-center justify-between px-4 lg:px-6 backdrop-blur-xl transition-all duration-150"
        style={{
          backgroundColor: 'var(--retro-header-bg)',
          borderBottom: scrolled ? '1px solid var(--retro-header-border)' : '1px solid transparent',
        }}
      >
        {/* Left: hamburger + search */}
        <div className="flex items-center gap-3 flex-1 max-w-sm">
          <button
            className="lg:hidden p-1.5 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors flex-shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
            onClick={() => setSidebarOpen((p) => !p)}
            aria-label="Toggle navigation"
            aria-expanded={sidebarOpen}
          >
            <span className="material-symbols-outlined text-[22px]" aria-hidden="true">
              {sidebarOpen ? 'close' : 'menu'}
            </span>
          </button>

          <div className="relative flex-1 hidden sm:block">
            <span className="absolute inset-y-0 left-0 flex items-center pl-3 pointer-events-none">
              <span className="material-symbols-outlined text-[15px] text-on-surface-variant">
                search
              </span>
            </span>
            <input
              id="library-search"
              name="library-search"
              type="search"
              autoComplete="off"
              placeholder="Search library…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={handleSearchKeyDown}
              className="w-full h-8 pl-9 pr-3 text-sm rounded-lg focus:outline-none transition-all duration-150"
              style={{
                backgroundColor: 'var(--retro-cream)',
                border: '1px solid var(--retro-muted)',
                color: 'var(--retro-ink)',
                fontFamily: "'Patrick Hand', cursive",
              }}
            />
          </div>
        </div>

        {/* Right: actions */}
        <div className="flex items-center gap-1">
          {/* Bell */}
          <div ref={notifRef} className="relative">
            <button
              onClick={() => {
                setShowNotifications((p) => !p);
                setShowStats(false);
                setShowAvatarMenu(false);
              }}
              className="p-2 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
              aria-label="Notifications"
              aria-expanded={showNotifications}
              aria-haspopup="dialog"
            >
              <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
                notifications
              </span>
            </button>
            {showNotifications && <NotificationPanel onClose={() => setShowNotifications(false)} />}
          </div>

          {/* Streak */}
          <div ref={statsRef} className="relative">
            <button
              onClick={() => {
                setShowStats((p) => !p);
                setShowNotifications(false);
                setShowAvatarMenu(false);
              }}
              className="p-2 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
              aria-label="Study streak"
              aria-expanded={showStats}
              aria-haspopup="dialog"
            >
              <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
                bolt
              </span>
            </button>
            {showStats && <StudyStatsPanel onClose={() => setShowStats(false)} />}
          </div>

          {/* Divider */}
          <div className="w-px h-5 bg-outline-variant mx-1.5" />

          {/* Upload CTA */}
          <Link
            to="/documents"
            className="flex items-center gap-1.5 h-8 px-3 rounded-lg text-sm font-semibold active:scale-[0.97] transition-transform duration-100 sticky-wiggle"
            style={{
              backgroundColor: 'var(--retro-sticky-yellow)',
              // Always-dark text on the bright sticky-note yellow — the
              // surface stays yellow in both themes so the foreground
              // doesn't follow --retro-ink (which flips to cream).
              color: 'var(--retro-on-sticky-yellow)',
              boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
              transform: 'rotate(-1deg)',
              fontFamily: "'Patrick Hand', cursive",
            }}
          >
            <span className="material-symbols-outlined text-[15px]">upload_file</span>
            <span className="hidden sm:inline">Upload</span>
          </Link>

          {/* Avatar + dropdown — see AvatarMenu.tsx. avatarRef stays here so
              the shared outside-click effect can track it alongside the
              other two dropdowns. */}
          <AvatarMenu
            ref={avatarRef}
            open={showAvatarMenu}
            onToggle={() => {
              setShowAvatarMenu((p) => !p);
              setShowNotifications(false);
              setShowStats(false);
            }}
            onClose={() => setShowAvatarMenu(false)}
            onLogout={handleLogout}
            user={user as AvatarMenuUser | null}
            initials={initials}
          />
        </div>
      </header>

      {/* ── Main Content ────────────────────────────────────────────────── */}
      <main className="pt-14 pb-16 lg:ml-60 min-h-screen" style={notebookBgStyle}>
        <div className="px-5 lg:px-8 max-w-screen-xl mx-auto py-8 animate-fade-up">{children}</div>
      </main>

      {showSupport && <SupportModal onClose={() => setShowSupport(false)} />}
    </div>
  );
};
