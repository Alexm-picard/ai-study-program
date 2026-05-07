import { forwardRef } from 'react';
import { Link } from 'react-router-dom';

export interface AvatarMenuUser {
  firstName?: string | null;
  lastName?: string | null;
  imageUrl?: string | null;
  /** Shape returned by Clerk's user object. */
  primaryEmailAddress?: { emailAddress?: string } | null;
}

export interface AvatarMenuProps {
  open: boolean;
  onToggle: () => void;
  onClose: () => void;
  onLogout: () => void | Promise<void>;
  user: AvatarMenuUser | null | undefined;
  initials: string;
}

/**
 * Avatar button + dropdown menu (account / settings / sign out).
 *
 * Parent is responsible for outside-click detection — it passes the
 * wrapping div ref to this component via ``ref`` so a single click-outside
 * handler in Layout can track all dropdowns (notifications, streak,
 * avatar) without each one re-implementing the pattern.
 */
export const AvatarMenu = forwardRef<HTMLDivElement, AvatarMenuProps>(function AvatarMenu(
  { open, onToggle, onClose, onLogout, user, initials },
  ref,
) {
  return (
    <div ref={ref} className="relative ml-1">
      <button
        onClick={onToggle}
        className="w-8 h-8 rounded-full overflow-hidden ring-2 ring-outline-variant hover:ring-primary/30 transition-shadow flex-shrink-0 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-primary focus-visible:ring-offset-2"
        aria-label="User menu"
        aria-expanded={open}
        aria-haspopup="menu"
      >
        {user?.imageUrl ? (
          <img
            src={user.imageUrl}
            alt={user.firstName ?? 'User'}
            className="w-full h-full object-cover"
          />
        ) : (
          <div
            className="w-full h-full bg-primary flex items-center justify-center text-on-primary text-xs font-bold"
            aria-hidden="true"
          >
            {initials}
          </div>
        )}
      </button>

      {open && (
        <div
          className="absolute right-0 top-10 w-52 rounded-xl shadow-2xl py-1.5 z-50"
          style={{
            backgroundColor: 'var(--retro-paper-dark)',
            border: '1px solid var(--retro-tan)',
          }}
          role="menu"
          aria-label="User account menu"
        >
          <div className="px-4 py-2.5 mb-1" style={{ borderBottom: '1px solid var(--retro-tan)' }}>
            <p className="text-sm font-semibold text-on-surface truncate">
              {user?.firstName} {user?.lastName}
            </p>
            <p className="text-xs text-on-surface-variant truncate mt-0.5">
              {user?.primaryEmailAddress?.emailAddress}
            </p>
          </div>
          <Link
            to="/account"
            onClick={onClose}
            role="menuitem"
            className="flex items-center gap-2.5 px-4 py-2 text-sm hover:bg-black/5 transition-colors retro-label focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-inset"
          >
            <span
              className="material-symbols-outlined text-[15px]"
              style={{ color: 'var(--retro-muted)' }}
              aria-hidden="true"
            >
              person
            </span>
            Account
          </Link>
          <Link
            to="/settings"
            onClick={onClose}
            role="menuitem"
            className="flex items-center gap-2.5 px-4 py-2 text-sm hover:bg-black/5 transition-colors retro-label focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-inset"
          >
            <span
              className="material-symbols-outlined text-[15px]"
              style={{ color: 'var(--retro-muted)' }}
              aria-hidden="true"
            >
              settings
            </span>
            Settings
          </Link>
          <div className="my-1" style={{ borderTop: '1px solid var(--retro-tan)' }} />
          <button
            onClick={() => {
              void onLogout();
            }}
            role="menuitem"
            className="flex items-center gap-2.5 px-4 py-2 text-sm text-error hover:bg-error/5 transition-colors w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-error focus-visible:ring-inset"
          >
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
              logout
            </span>
            Sign out
          </button>
        </div>
      )}
    </div>
  );
});

export default AvatarMenu;
