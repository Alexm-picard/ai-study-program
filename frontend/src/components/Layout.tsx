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
  { icon: 'grid_view',    label: 'Dashboard',  to: '/dashboard' },
  { icon: 'folder_open',  label: 'Library',    to: '/documents' },
  { icon: 'edit_note',    label: 'StudyDocs',  to: '/docs' },
  { icon: 'quiz',         label: 'Flashcards', to: '/flashcards' },
  { icon: 'chat_bubble',  label: 'Study',      to: '/study' },
  { icon: 'groups',       label: 'Study Pack', to: '/study-pack' },
  { icon: 'history',      label: 'History',    to: '/history' },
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
    <div className="absolute right-0 top-11 w-80 rounded-xl shadow-2xl z-50 overflow-hidden" style={{ backgroundColor: '#f5f3e8', border: '1px solid #d4cdb8' }}>
      <div className="px-4 py-3 flex justify-between items-center" style={{ borderBottom: '1px solid #d4cdb8' }}>
        <h3 className="text-sm font-semibold retro-heading">Notifications</h3>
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
          <span
            className="material-symbols-outlined text-3xl text-on-surface-variant/30 block mb-2"
            style={{ fontVariationSettings: "'FILL' 1" }}
          >
            check_circle
          </span>
          <p className="text-sm font-semibold text-on-surface">All caught up</p>
          <p className="text-xs text-on-surface-variant mt-1">No pending reviews or documents.</p>
        </div>
      ) : (
        <div className="divide-y max-h-72 overflow-y-auto" style={{ borderColor: '#d4cdb8' }}>
          {dueCards.length > 0 && (
            <button
              onClick={() => { navigate('/flashcards'); onClose(); }}
              className="w-full flex items-start gap-3 p-4 hover:bg-black/5 transition-colors text-left"
            >
              <div className="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0 mt-0.5" style={{ backgroundColor: 'rgba(26,58,92,0.1)' }}>
                <span className="material-symbols-outlined text-[16px]" style={{ color: '#1a3a5c' }}>quiz</span>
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
    <div className="absolute right-0 top-11 w-64 rounded-xl shadow-2xl z-50 overflow-hidden" style={{ backgroundColor: '#f5f3e8', border: '1px solid #d4cdb8' }}>
      <div className="p-4" style={{ borderBottom: '1px solid #d4cdb8' }}>
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0" style={{ backgroundColor: '#e5e0cc' }}>
            <span className="material-symbols-outlined text-[20px] text-warning">local_fire_department</span>
          </div>
          <div>
            {loading ? (
              <div className="skeleton h-6 w-12 mb-1" />
            ) : (
              <p className="text-lg font-bold leading-none retro-heading">
                {streak} <span className="text-sm font-normal retro-label">day{streak !== 1 ? 's' : ''}</span>
              </p>
            )}
            <p className="text-xs retro-label">Study streak</p>
          </div>
        </div>
      </div>
      <div className="p-3 space-y-2">
        <button
          onClick={() => { navigate('/study'); onClose(); }}
          className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-semibold hover:opacity-90 transition-opacity sticky-wiggle"
          style={{ backgroundColor: '#fef08a', color: '#1c1410', fontFamily: "'Patrick Hand', cursive", boxShadow: '2px 2px 0 rgba(0,0,0,0.12)' }}
        >
          <span className="material-symbols-outlined text-[17px]">psychology</span>
          Start Study Session
        </button>
        <button
          onClick={() => { navigate('/flashcards'); onClose(); }}
          className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-sm font-semibold hover:bg-black/5 transition-colors"
          style={{ backgroundColor: '#ede9d8', color: '#1c1410', fontFamily: "'Patrick Hand', cursive" }}
        >
          <span className="material-symbols-outlined text-[17px]">quiz</span>
          Review Flashcards
        </button>
      </div>
    </div>
  );
}

// ── Retro notebook background style objects ────────────────────────────────

const notebookBgStyle: React.CSSProperties = {
  backgroundColor: '#faf9f0',
  backgroundImage: [
    'repeating-linear-gradient(to bottom, transparent 0px, transparent 31px, rgba(147,197,253,0.4) 31px, rgba(147,197,253,0.4) 32px)',
    'linear-gradient(to right, transparent 51px, rgba(239,68,68,0.35) 51px, rgba(239,68,68,0.35) 52px, transparent 52px)',
  ].join(', '),
};

// ── Nav item ───────────────────────────────────────────────────────────────

function NavItem({
  icon,
  label,
  to,
  active,
  onClick,
}: {
  icon: string;
  label: string;
  to: string;
  active: boolean;
  onClick?: () => void;
}) {
  return (
    <Link
      to={to}
      onClick={onClick}
      className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-all duration-100"
      style={{
        fontFamily: "'Patrick Hand', cursive",
        backgroundColor: active ? 'rgba(26,58,92,0.1)' : 'transparent',
        color: active ? '#1a3a5c' : '#3d2c22',
        fontWeight: active ? 700 : 500,
      }}
    >
      <span
        className="material-symbols-outlined text-[18px] flex-shrink-0"
        style={{ fontVariationSettings: active ? "'FILL' 1" : "'FILL' 0" }}
      >
        {icon}
      </span>
      <span className="truncate">{label}</span>
    </Link>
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

  // Load retro fonts globally
  useEffect(() => {
    const id = 'retro-fonts-layout';
    if (document.getElementById(id)) return;
    const link = document.createElement('link');
    link.id = id;
    link.rel = 'stylesheet';
    link.href = 'https://fonts.googleapis.com/css2?family=Kalam:wght@300;400;700&family=Patrick+Hand&display=swap';
    document.head.appendChild(link);
  }, []);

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
    if (to === '/dashboard') return location.pathname === '/dashboard';
    if (to === '/study') return location.pathname === '/study' || location.pathname.startsWith('/study/');
    if (to === '/docs') return location.pathname === '/docs' || location.pathname.startsWith('/docs/');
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

      {/* ── Sidebar ────────────────────────────────────────────────────── */}
      <nav
        className={`
          fixed left-0 top-0 h-screen w-60 flex flex-col
          z-50 transition-transform duration-200
          lg:translate-x-0
          ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}
        `}
        style={{ backgroundColor: '#f5f3e8', borderRight: '1px solid #d4cdb8' }}
      >
        {/* Brand */}
        <div className="h-14 flex items-center px-5 flex-shrink-0" style={{ borderBottom: '1px solid #d4cdb8' }}>
          <Link
            to="/dashboard"
            className="flex items-center gap-2.5"
            onClick={() => setSidebarOpen(false)}
          >
            <div className="w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0" style={{ backgroundColor: '#1a3a5c' }}>
              <span
                className="material-symbols-outlined text-[17px]"
                style={{ color: '#ffffff', fontVariationSettings: "'FILL' 1" }}
              >
                lightbulb
              </span>
            </div>
            <span style={{ fontFamily: "'Kalam', cursive", fontWeight: 700, fontSize: '1.1rem', color: '#1c1410' }}>
              StudyForesight
            </span>
          </Link>
        </div>

        {/* Primary nav */}
        <div className="flex-1 overflow-y-auto py-4 px-3">
          <div className="space-y-0.5">
            {navItems.map(({ icon, label, to }) => (
              <NavItem
                key={label}
                icon={icon}
                label={label}
                to={to}
                active={isActive(to)}
                onClick={() => setSidebarOpen(false)}
              />
            ))}
          </div>

          {/* Divider + secondary nav */}
          <div className="mt-4 pt-4 space-y-0.5" style={{ borderTop: '1px solid #d4cdb8' }}>
            <NavItem
              icon="settings"
              label="Settings"
              to="/settings"
              active={isActive('/settings')}
              onClick={() => setSidebarOpen(false)}
            />
            <NavItem
              icon="person"
              label="Account"
              to="/account"
              active={isActive('/account')}
              onClick={() => setSidebarOpen(false)}
            />
          </div>
        </div>

        {/* Bottom actions */}
        <div className="p-3 flex-shrink-0 space-y-0.5" style={{ borderTop: '1px solid #d4cdb8' }}>
          <button
            onClick={() => setShowSupport(true)}
            className="flex items-center gap-3 px-3 py-2.5 rounded-lg w-full text-sm font-medium transition-colors hover:bg-black/5"
            style={{ fontFamily: "'Patrick Hand', cursive", color: '#3d2c22' }}
          >
            <span className="material-symbols-outlined text-[18px]">help_outline</span>
            <span>Support</span>
          </button>
          <button
            onClick={handleLogout}
            className="flex items-center gap-3 px-3 py-2.5 rounded-lg w-full text-sm font-medium transition-colors hover:bg-error/5 hover:text-error"
            style={{ fontFamily: "'Patrick Hand', cursive", color: '#3d2c22' }}
          >
            <span className="material-symbols-outlined text-[18px]">logout</span>
            <span>Sign out</span>
          </button>
        </div>
      </nav>

      {/* ── Top Header ─────────────────────────────────────────────────── */}
      <header
        className="fixed top-0 left-0 right-0 lg:left-60 z-40 h-14 flex items-center justify-between px-4 lg:px-6 backdrop-blur-xl transition-all duration-150"
        style={{
          backgroundColor: 'rgba(250,249,240,0.95)',
          borderBottom: scrolled ? '1px solid rgba(147,197,253,0.4)' : '1px solid transparent',
        }}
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

          <div className="relative flex-1 hidden sm:block">
            <span className="absolute inset-y-0 left-0 flex items-center pl-3 pointer-events-none">
              <span className="material-symbols-outlined text-[15px] text-on-surface-variant">search</span>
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
              className="w-full h-8 pl-9 pr-3 text-sm rounded-lg focus:outline-none transition-all duration-150"
              style={{
                backgroundColor: '#faf9f0',
                border: '1px solid #8a7f6e',
                color: '#1c1410',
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
              onClick={() => { setShowNotifications(p => !p); setShowStats(false); setShowAvatarMenu(false); }}
              className="p-2 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors"
              aria-label="Notifications"
            >
              <span className="material-symbols-outlined text-[19px]">notifications</span>
            </button>
            {showNotifications && <NotificationPanel onClose={() => setShowNotifications(false)} />}
          </div>

          {/* Streak */}
          <div ref={statsRef} className="relative">
            <button
              onClick={() => { setShowStats(p => !p); setShowNotifications(false); setShowAvatarMenu(false); }}
              className="p-2 text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors"
              aria-label="Study streak"
            >
              <span className="material-symbols-outlined text-[19px]">bolt</span>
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
              backgroundColor: '#fef08a',
              color: '#1c1410',
              boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
              transform: 'rotate(-1deg)',
              fontFamily: "'Patrick Hand', cursive",
            }}
          >
            <span className="material-symbols-outlined text-[15px]">upload_file</span>
            <span className="hidden sm:inline">Upload</span>
          </Link>

          {/* Avatar + dropdown */}
          <div ref={avatarRef} className="relative ml-1">
            <button
              onClick={() => { setShowAvatarMenu(p => !p); setShowNotifications(false); setShowStats(false); }}
              className="w-8 h-8 rounded-full overflow-hidden ring-2 ring-outline-variant hover:ring-primary/30 transition-shadow flex-shrink-0"
              aria-label="User menu"
              aria-expanded={showAvatarMenu}
            >
              {user?.imageUrl ? (
                <img src={user.imageUrl} alt={user.firstName ?? 'User'} className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full bg-primary flex items-center justify-center text-on-primary text-xs font-bold">
                  {initials}
                </div>
              )}
            </button>

            {showAvatarMenu && (
              <div className="absolute right-0 top-10 w-52 rounded-xl shadow-2xl py-1.5 z-50" style={{ backgroundColor: '#f5f3e8', border: '1px solid #d4cdb8' }}>
                <div className="px-4 py-2.5 mb-1" style={{ borderBottom: '1px solid #d4cdb8' }}>
                  <p className="text-sm font-semibold text-on-surface truncate">
                    {user?.firstName} {user?.lastName}
                  </p>
                  <p className="text-xs text-on-surface-variant truncate mt-0.5">
                    {(user as { primaryEmailAddress?: { emailAddress?: string } })?.primaryEmailAddress?.emailAddress}
                  </p>
                </div>
                <Link
                  to="/account"
                  onClick={() => setShowAvatarMenu(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-sm hover:bg-black/5 transition-colors retro-label"
                >
                  <span className="material-symbols-outlined text-[15px]" style={{ color: '#8a7f6e' }}>person</span>
                  Account
                </Link>
                <Link
                  to="/settings"
                  onClick={() => setShowAvatarMenu(false)}
                  className="flex items-center gap-2.5 px-4 py-2 text-sm hover:bg-black/5 transition-colors retro-label"
                >
                  <span className="material-symbols-outlined text-[15px]" style={{ color: '#8a7f6e' }}>settings</span>
                  Settings
                </Link>
                <div className="my-1" style={{ borderTop: '1px solid #d4cdb8' }} />
                <button
                  onClick={handleLogout}
                  className="flex items-center gap-2.5 px-4 py-2 text-sm text-error hover:bg-error/5 transition-colors w-full text-left"
                >
                  <span className="material-symbols-outlined text-[15px]">logout</span>
                  Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* ── Main Content ────────────────────────────────────────────────── */}
      <main className="pt-14 pb-16 lg:ml-60 min-h-screen" style={notebookBgStyle}>
        <div className="px-5 lg:px-8 max-w-screen-xl mx-auto py-8 animate-fade-up">
          {children}
        </div>
      </main>

      {showSupport && <SupportModal onClose={() => setShowSupport(false)} />}
    </div>
  );
};
