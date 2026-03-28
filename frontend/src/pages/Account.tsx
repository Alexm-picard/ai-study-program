import { Link } from 'react-router-dom';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';

export const Account = () => {
  const { user } = useAuth();

  const tier = (user?.publicMetadata as { subscription_tier?: string })?.subscription_tier ?? 'Free';
  const tierLabel = tier.charAt(0).toUpperCase() + tier.slice(1).toLowerCase();
  const isPro = tier.toUpperCase() !== 'FREE';

  const fullName = [user?.firstName, user?.lastName].filter(Boolean).join(' ') || 'User';
  const email = (user as any)?.primaryEmailAddress?.emailAddress ?? '';
  const memberSince = user?.createdAt
    ? new Date(user.createdAt).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
    : '—';
  const initials = (user?.firstName?.[0] ?? '') + (user?.lastName?.[0] ?? '') || 'U';

  return (
    <Layout>
      <div className="max-w-2xl mx-auto">

        <header className="mb-10">
          <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Your Profile</p>
          <h2 className="font-newsreader text-4xl font-bold text-on-surface">Account</h2>
        </header>

        {/* Profile card */}
        <section className="bg-surface-container-low rounded-2xl border border-outline-variant/20 p-8 mb-4">
          <div className="flex items-center gap-5 mb-8">
            <div className="w-16 h-16 rounded-2xl overflow-hidden flex-shrink-0 shadow-sm">
              {user?.imageUrl ? (
                <img src={user.imageUrl} alt={fullName} className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full bg-primary flex items-center justify-center text-on-primary text-xl font-bold font-manrope">
                  {initials}
                </div>
              )}
            </div>
            <div className="flex-1 min-w-0">
              <h3 className="font-semibold text-lg text-on-surface truncate">{fullName}</h3>
              <p className="text-sm text-on-surface-variant font-inter truncate">{email}</p>
            </div>
            {!isPro && (
              <Link
                to="/account"
                onClick={() => {}}
                className="flex-shrink-0 text-xs font-bold bg-primary text-on-primary px-4 py-2 rounded-xl hover:opacity-90 transition-all"
              >
                Upgrade to Pro
              </Link>
            )}
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="bg-surface-container rounded-xl px-4 py-4">
              <p className="text-[10px] uppercase tracking-widest text-on-surface-variant font-inter font-bold mb-1">Plan</p>
              <div className="flex items-center gap-1.5">
                <span className="material-symbols-outlined text-[16px] text-primary">workspace_premium</span>
                <p className="font-bold text-on-surface text-sm">{tierLabel}</p>
              </div>
            </div>
            <div className="bg-surface-container rounded-xl px-4 py-4">
              <p className="text-[10px] uppercase tracking-widest text-on-surface-variant font-inter font-bold mb-1">Member Since</p>
              <p className="font-bold text-on-surface text-sm">{memberSince}</p>
            </div>
            <div className="bg-surface-container rounded-xl px-4 py-4">
              <p className="text-[10px] uppercase tracking-widest text-on-surface-variant font-inter font-bold mb-1">Auth</p>
              <div className="flex items-center gap-1.5">
                <span className="material-symbols-outlined text-[16px] text-on-surface-variant">lock</span>
                <p className="font-bold text-on-surface text-sm">Clerk</p>
              </div>
            </div>
          </div>
        </section>

        {/* Quick links */}
        <section className="bg-surface-container-low rounded-2xl border border-outline-variant/20 overflow-hidden">
          <div className="divide-y divide-outline-variant/20">
            <Link
              to="/settings"
              className="flex items-center justify-between px-6 py-4 hover:bg-surface-container transition-colors group"
            >
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-xl bg-surface-container flex items-center justify-center group-hover:bg-primary/10 transition-colors">
                  <span className="material-symbols-outlined text-[18px] text-on-surface-variant group-hover:text-primary transition-colors">settings</span>
                </div>
                <div>
                  <p className="text-sm font-semibold text-on-surface">Preferences</p>
                  <p className="text-xs text-on-surface-variant font-inter">Study goals, appearance</p>
                </div>
              </div>
              <span className="material-symbols-outlined text-[18px] text-on-surface-variant/40 group-hover:text-primary transition-colors">chevron_right</span>
            </Link>

            <Link
              to="/history"
              className="flex items-center justify-between px-6 py-4 hover:bg-surface-container transition-colors group"
            >
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-xl bg-surface-container flex items-center justify-center group-hover:bg-primary/10 transition-colors">
                  <span className="material-symbols-outlined text-[18px] text-on-surface-variant group-hover:text-primary transition-colors">history_edu</span>
                </div>
                <div>
                  <p className="text-sm font-semibold text-on-surface">Study History</p>
                  <p className="text-xs text-on-surface-variant font-inter">View all past sessions</p>
                </div>
              </div>
              <span className="material-symbols-outlined text-[18px] text-on-surface-variant/40 group-hover:text-primary transition-colors">chevron_right</span>
            </Link>

            <Link
              to="/documents"
              className="flex items-center justify-between px-6 py-4 hover:bg-surface-container transition-colors group"
            >
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 rounded-xl bg-surface-container flex items-center justify-center group-hover:bg-primary/10 transition-colors">
                  <span className="material-symbols-outlined text-[18px] text-on-surface-variant group-hover:text-primary transition-colors">folder_open</span>
                </div>
                <div>
                  <p className="text-sm font-semibold text-on-surface">Document Library</p>
                  <p className="text-xs text-on-surface-variant font-inter">Manage your uploads</p>
                </div>
              </div>
              <span className="material-symbols-outlined text-[18px] text-on-surface-variant/40 group-hover:text-primary transition-colors">chevron_right</span>
            </Link>
          </div>
        </section>

      </div>
    </Layout>
  );
};
