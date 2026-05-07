import { Link } from 'react-router-dom';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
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
  const { user } = useAuth();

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
      </div>
    </Layout>
  );
};
