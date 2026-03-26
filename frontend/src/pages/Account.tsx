import { useState } from 'react';
import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../lib/api';

export const Account = () => {
  const { user } = useAuth();
  const [upgrading, setUpgrading] = useState(false);

  const handleUpgrade = async () => {
    setUpgrading(true);
    try {
      const { approvalUrl } = await api.createPaypalSubscription('PREMIUM');
      window.location.href = approvalUrl;
    } finally {
      setUpgrading(false);
    }
  };

  const tier = (user?.publicMetadata as { subscription_tier?: string })?.subscription_tier ?? 'FREE';
  const isPro = tier.toUpperCase() !== 'FREE';
  const tierLabel = tier.charAt(0).toUpperCase() + tier.slice(1).toLowerCase();

  return (
    <Layout>
      <div className="max-w-2xl mx-auto">

        <header className="mb-10">
          <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Your Profile</p>
          <h2 className="font-newsreader text-4xl font-bold text-on-surface">Account</h2>
        </header>

        {/* Profile */}
        <section className="bg-surface-container-low rounded-xl p-8 mb-6">
          <h3 className="font-newsreader text-xl font-semibold mb-6">Profile</h3>
          <div className="flex items-center gap-5 mb-6">
            <div className="w-16 h-16 rounded-full overflow-hidden flex-shrink-0">
              {user?.imageUrl ? (
                <img src={user.imageUrl} alt={user.firstName ?? 'User'} className="w-full h-full object-cover" />
              ) : (
                <div className="w-full h-full bg-primary flex items-center justify-center text-on-primary text-2xl font-bold">
                  {user?.firstName?.[0] ?? 'U'}
                </div>
              )}
            </div>
            <div>
              <p className="font-semibold text-lg text-on-surface">
                {[user?.firstName, user?.lastName].filter(Boolean).join(' ') || 'User'}
              </p>
              <p className="text-sm text-slate-500 font-inter">
                {(user as any)?.primaryEmailAddress?.emailAddress ?? ''}
              </p>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div className="bg-surface-container-highest rounded-lg px-4 py-3">
              <p className="text-[10px] uppercase tracking-widest text-slate-500 font-inter font-bold mb-0.5">Plan</p>
              <p className="font-semibold text-on-surface">{isPro ? 'Pro' : 'Free'}</p>
            </div>
            <div className="bg-surface-container-highest rounded-lg px-4 py-3">
              <p className="text-[10px] uppercase tracking-widest text-slate-500 font-inter font-bold mb-0.5">Member Since</p>
              <p className="font-semibold text-on-surface">
                {user?.createdAt
                  ? new Date(user.createdAt).toLocaleDateString('en-US', { month: 'short', year: 'numeric' })
                  : '—'}
              </p>
            </div>
          </div>
        </section>

        {/* Subscription */}
        <section className="bg-surface-container-low rounded-xl p-8 mb-6">
          <h3 className="font-newsreader text-xl font-semibold mb-4">Subscription</h3>

          {isPro ? (
            <div className="flex items-center gap-4 p-4 bg-green-50 rounded-xl border border-green-100">
              <span className="material-symbols-outlined text-green-600 text-3xl">workspace_premium</span>
              <div>
                <p className="font-semibold text-green-800">{tierLabel} Plan — Active</p>
                <p className="text-sm text-green-700 font-inter mt-0.5">
                  You have full access to all features.
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-center gap-4 p-4 bg-slate-100 rounded-xl">
                <span className="material-symbols-outlined text-slate-500 text-3xl">person</span>
                <div>
                  <p className="font-semibold text-on-surface">Free Plan</p>
                  <p className="text-sm text-slate-500 font-inter mt-0.5">Limited documents and features.</p>
                </div>
              </div>

              <div
                className="rounded-xl p-6"
                style={{ background: 'rgba(54, 0, 148, 0.06)', border: '1px solid rgba(31, 0, 93, 0.06)' }}
              >
                <div className="flex items-center gap-3 mb-4">
                  <span className="material-symbols-outlined text-2xl text-primary">workspace_premium</span>
                  <h4 className="font-newsreader text-lg font-semibold">Upgrade to Pro</h4>
                </div>
                <ul className="space-y-2 text-sm text-slate-600 font-inter mb-5">
                  {[
                    'Unlimited documents & storage',
                    'Advanced AI study modes',
                    'Priority document processing',
                    'Export flashcards to Anki',
                  ].map(f => (
                    <li key={f} className="flex items-center gap-2">
                      <span className="material-symbols-outlined text-primary text-[16px]">check_circle</span>
                      {f}
                    </li>
                  ))}
                </ul>

                <button
                  onClick={handleUpgrade}
                  disabled={upgrading}
                  className="w-full bg-primary text-on-primary py-3 rounded-xl font-bold text-sm hover:opacity-90 transition-all flex items-center justify-center gap-2 disabled:opacity-60"
                >
                  <span className="material-symbols-outlined text-[18px]">workspace_premium</span>
                  {upgrading ? 'Redirecting…' : 'Upgrade to Pro'}
                </button>
              </div>
            </div>
          )}
        </section>

      </div>
    </Layout>
  );
};
