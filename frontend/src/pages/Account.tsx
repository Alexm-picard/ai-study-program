import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';
import { apiErrorMessage } from '../lib/apiError';
import type React from 'react';

const graphCardStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-graph-bg)',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 3,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.07)',
};

interface QuickLinkProps {
  to: string;
  icon: string;
  title: string;
  description: string;
}

function QuickLink({ to, icon, title, description }: QuickLinkProps) {
  return (
    <Link
      to={to}
      className="flex items-center justify-between px-5 py-4 hover:bg-black/5 transition-colors group"
    >
      <div className="flex items-center gap-3.5">
        <div
          className="w-9 h-9 rounded-xl flex items-center justify-center group-hover:bg-primary/10 transition-colors flex-shrink-0"
          style={{ backgroundColor: '#e5e0cc' }}
        >
          <span
            className="material-symbols-outlined text-[17px] transition-colors"
            style={{ color: 'var(--retro-muted)' }}
          >
            {icon}
          </span>
        </div>
        <div>
          <p className="text-sm font-semibold text-on-surface">{title}</p>
          <p className="text-xs text-on-surface-variant">{description}</p>
        </div>
      </div>
      <span className="material-symbols-outlined text-[17px] text-on-surface-variant/30 group-hover:text-primary transition-colors">
        chevron_right
      </span>
    </Link>
  );
}

export const Account = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [confirmText, setConfirmText] = useState('');
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');

  const handleDeleteAccount = async () => {
    setDeleting(true);
    setDeleteError('');
    try {
      const result = await api.deleteAccount();
      // Backend returns deletion timestamps; we surface the recovery window
      // in a final toast-like message before signing the user out.
      const recoveryDate = new Date(result.permanentDeleteAt).toLocaleDateString();
      alert(
        `Your account is marked for deletion. You can sign back in before ${recoveryDate} to recover it; after that, all data is permanently removed.`,
      );
      await logout();
      navigate('/', { replace: true });
    } catch (err: unknown) {
      setDeleteError(apiErrorMessage(err, 'Failed to delete account. Please try again.'));
      setDeleting(false);
    }
  };

  const tier =
    (user?.publicMetadata as { subscription_tier?: string })?.subscription_tier ?? 'free';
  const tierLabel = tier.charAt(0).toUpperCase() + tier.slice(1).toLowerCase();
  const isPro = tier.toLowerCase() !== 'free';

  const fullName = [user?.firstName, user?.lastName].filter(Boolean).join(' ') || 'User';
  const email =
    (user as { primaryEmailAddress?: { emailAddress?: string } })?.primaryEmailAddress
      ?.emailAddress ?? '';
  const memberSince = user?.createdAt
    ? new Date(user.createdAt).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
    : '—';
  const initials = (user?.firstName?.[0] ?? '') + (user?.lastName?.[0] ?? '') || 'U';

  return (
    <Layout>
      <div className="max-w-2xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <p className="page-eyebrow">Your Profile</p>
          <h1 className="page-title">Account</h1>
        </div>

        {/* Profile card */}
        <section className="overflow-hidden mb-4" style={graphCardStyle}>
          {/* Avatar + name */}
          <div
            className="px-6 pt-6 pb-5 flex items-center gap-5"
            style={{ borderBottom: '1px solid #e0d9c8' }}
          >
            <div className="w-16 h-16 rounded-2xl overflow-hidden flex-shrink-0 ring-2 ring-outline-variant">
              {user?.imageUrl ? (
                <img src={user.imageUrl} alt={fullName} className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full bg-primary flex items-center justify-center text-on-primary text-xl font-bold">
                  {initials}
                </div>
              )}
            </div>
            <div className="flex-1 min-w-0">
              <h2 className="font-bold text-lg text-on-surface leading-tight truncate">
                {fullName}
              </h2>
              <p className="text-sm text-on-surface-variant truncate mt-0.5">{email}</p>
            </div>
          </div>

          {/* Stats row */}
          <div className="grid grid-cols-3 divide-x" style={{ borderColor: '#e0d9c8' }}>
            <div className="px-5 py-4 text-center">
              <p className="text-[10px] uppercase tracking-widest text-on-surface-variant font-bold mb-1.5">
                Plan
              </p>
              <div className="flex items-center justify-center gap-1.5">
                <span
                  className={`material-symbols-outlined text-[15px] ${isPro ? 'text-amber-500' : 'text-on-surface-variant'}`}
                  style={{ fontVariationSettings: isPro ? "'FILL' 1" : "'FILL' 0" }}
                >
                  workspace_premium
                </span>
                <p className="font-bold text-on-surface text-sm">{tierLabel}</p>
              </div>
            </div>
            <div className="px-5 py-4 text-center">
              <p className="text-[10px] uppercase tracking-widest text-on-surface-variant font-bold mb-1.5">
                Member since
              </p>
              <p className="font-bold text-on-surface text-sm leading-tight">{memberSince}</p>
            </div>
            <div className="px-5 py-4 text-center">
              <p className="text-[10px] uppercase tracking-widest text-on-surface-variant font-bold mb-1.5">
                Auth
              </p>
              <div className="flex items-center justify-center gap-1.5">
                <span className="material-symbols-outlined text-[15px] text-on-surface-variant">
                  lock
                </span>
                <p className="font-bold text-on-surface text-sm">Clerk</p>
              </div>
            </div>
          </div>
        </section>

        {/* Quick links */}
        <section className="overflow-hidden" style={graphCardStyle}>
          <div className="divide-y" style={{ borderColor: '#e0d9c8' }}>
            <QuickLink
              to="/settings"
              icon="settings"
              title="Preferences"
              description="Study goals, appearance, notifications"
            />
            <QuickLink
              to="/history"
              icon="history_edu"
              title="Study History"
              description="View all past sessions"
            />
            <QuickLink
              to="/documents"
              icon="folder_open"
              title="Document Library"
              description="Manage your uploaded files"
            />
            <QuickLink
              to="/flashcards"
              icon="quiz"
              title="Flashcard Review"
              description="Spaced repetition queue"
            />
          </div>
        </section>

        {/* Danger zone */}
        <section
          className="overflow-hidden mt-6"
          style={{ ...graphCardStyle, borderColor: 'rgba(239,68,68,0.25)' }}
        >
          <div className="px-6 py-5" style={{ borderBottom: '1px solid rgba(239,68,68,0.25)' }}>
            <h2 className="font-semibold text-error retro-heading">Danger Zone</h2>
            <p className="text-xs mt-0.5 retro-label">
              Permanent. Recoverable for 30 days, then deleted forever.
            </p>
          </div>
          <div className="px-6 py-5 flex items-center justify-between gap-4">
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-on-surface">Delete account</p>
              <p className="text-xs text-on-surface-variant mt-0.5">
                Removes your documents, flashcards, chat history, and study sessions.
              </p>
            </div>
            <button
              onClick={() => setConfirmOpen(true)}
              className="btn btn-secondary btn-sm text-error border-error/30 hover:bg-error/5 flex-shrink-0"
            >
              Delete account
            </button>
          </div>
        </section>
      </div>

      {/* Delete confirmation modal */}
      {confirmOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-account-title"
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40"
          onClick={() => !deleting && setConfirmOpen(false)}
        >
          <div
            className="bg-surface rounded-xl shadow-xl max-w-md w-full p-6"
            style={{ border: '1px solid var(--md-sys-color-outline-variant)' }}
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="delete-account-title" className="text-lg font-bold text-on-surface mb-2">
              Delete your account?
            </h2>
            <p className="text-sm text-on-surface-variant mb-1">
              This marks your account for deletion. You can sign back in within{' '}
              <strong className="text-on-surface">30 days</strong> to recover it. After that, all
              your data is permanently removed.
            </p>
            <p className="text-sm text-on-surface-variant mb-4">
              Type <strong className="text-on-surface">DELETE</strong> to confirm.
            </p>
            <input
              type="text"
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              placeholder="DELETE"
              autoFocus
              disabled={deleting}
              className="w-full px-3 py-2 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-error mb-3"
              style={{
                backgroundColor: 'var(--retro-cream)',
                border: '1px solid #8a7f6e',
                color: 'var(--retro-ink)',
              }}
            />
            {deleteError && (
              <div className="flex items-center gap-2 text-sm text-error bg-error-container/20 border border-error/15 rounded-lg px-3 py-2 mb-3">
                <span className="material-symbols-outlined text-[16px]">error</span>
                {deleteError}
              </div>
            )}
            <div className="flex items-center justify-end gap-2">
              <button
                onClick={() => {
                  setConfirmOpen(false);
                  setConfirmText('');
                  setDeleteError('');
                }}
                disabled={deleting}
                className="btn btn-secondary btn-sm"
              >
                Cancel
              </button>
              <button
                onClick={handleDeleteAccount}
                disabled={confirmText !== 'DELETE' || deleting}
                className="btn btn-primary btn-sm bg-error hover:bg-error/90 text-on-error"
              >
                {deleting ? 'Deleting…' : 'Delete account'}
              </button>
            </div>
          </div>
        </div>
      )}
    </Layout>
  );
};
