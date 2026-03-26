import { Layout } from '../components/Layout';
import { useAuth } from '../contexts/AuthContext';

export const Account = () => {
  const { user } = useAuth();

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

      </div>
    </Layout>
  );
};
