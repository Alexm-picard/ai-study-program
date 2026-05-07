import { Link } from 'react-router-dom';

/**
 * Left-hand navigation rail (fixed, w-60, full height) for the Layout.
 *
 * Extracted from Layout.tsx so the main shell stays under the component
 * size budget. Owns nothing but props — parent keeps ``sidebarOpen``
 * state + the logout/support handlers.
 */

export interface SidebarNavItem {
  icon: string;
  label: string;
  to: string;
}

export interface SidebarProps {
  open: boolean;
  navItems: readonly SidebarNavItem[];
  isActive: (to: string) => boolean;
  onClose: () => void;
  onShowSupport: () => void;
  onLogout: () => void | Promise<void>;
}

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
      className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-all duration-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      style={{
        fontFamily: "'Patrick Hand', cursive",
        backgroundColor: active ? 'rgba(26,58,92,0.1)' : 'transparent',
        color: active ? 'var(--retro-navy)' : 'var(--retro-ink-light)',
        fontWeight: active ? 700 : 500,
      }}
      aria-current={active ? 'page' : undefined}
    >
      <span
        className="material-symbols-outlined text-[18px] flex-shrink-0"
        style={{ fontVariationSettings: active ? "'FILL' 1" : "'FILL' 0" }}
        aria-hidden="true"
      >
        {icon}
      </span>
      <span className="truncate">{label}</span>
    </Link>
  );
}

export function Sidebar({
  open,
  navItems,
  isActive,
  onClose,
  onShowSupport,
  onLogout,
}: SidebarProps) {
  return (
    <nav
      className={`
        fixed left-0 top-0 h-screen w-60 flex flex-col
        z-50 transition-transform duration-200
        lg:translate-x-0
        ${open ? 'translate-x-0' : '-translate-x-full'}
      `}
      style={{
        backgroundColor: 'var(--retro-paper-dark)',
        borderRight: '1px solid var(--retro-tan)',
      }}
      aria-label="Main navigation"
    >
      {/* Brand */}
      <div
        className="h-14 flex items-center px-5 flex-shrink-0"
        style={{ borderBottom: '1px solid var(--retro-tan)' }}
      >
        <Link
          to="/dashboard"
          className="flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
          onClick={onClose}
        >
          <div
            className="w-8 h-8 rounded-xl flex items-center justify-center flex-shrink-0"
            style={{ backgroundColor: 'var(--retro-navy)' }}
            aria-hidden="true"
          >
            <span
              className="material-symbols-outlined text-[17px]"
              style={{ color: '#ffffff', fontVariationSettings: "'FILL' 1" }}
            >
              lightbulb
            </span>
          </div>
          <span
            style={{
              fontFamily: "'Kalam', cursive",
              fontWeight: 700,
              fontSize: '1.1rem',
              color: 'var(--retro-ink)',
            }}
          >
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
              onClick={onClose}
            />
          ))}
        </div>

        <div className="mt-4 pt-4 space-y-0.5" style={{ borderTop: '1px solid var(--retro-tan)' }}>
          <NavItem
            icon="settings"
            label="Settings"
            to="/settings"
            active={isActive('/settings')}
            onClick={onClose}
          />
          <NavItem
            icon="person"
            label="Account"
            to="/account"
            active={isActive('/account')}
            onClick={onClose}
          />
        </div>
      </div>

      {/* Bottom actions */}
      <div
        className="p-3 flex-shrink-0 space-y-0.5"
        style={{ borderTop: '1px solid var(--retro-tan)' }}
      >
        <button
          onClick={onShowSupport}
          className="flex items-center gap-3 px-3 py-2.5 rounded-lg w-full text-sm font-medium transition-colors hover:bg-black/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          style={{
            fontFamily: "'Patrick Hand', cursive",
            color: 'var(--retro-ink-light)',
          }}
        >
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
            help_outline
          </span>
          <span>Support</span>
        </button>
        <button
          onClick={() => {
            void onLogout();
          }}
          className="flex items-center gap-3 px-3 py-2.5 rounded-lg w-full text-sm font-medium transition-colors hover:bg-error/5 hover:text-error focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-error"
          style={{
            fontFamily: "'Patrick Hand', cursive",
            color: 'var(--retro-ink-light)',
          }}
        >
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
            logout
          </span>
          <span>Sign out</span>
        </button>
      </div>
    </nav>
  );
}

export default Sidebar;
