import { useState, useEffect } from 'react';
import { Layout } from '../components/Layout';
import { api } from '../lib/api';
import type { UserPreferences } from '../types/index';
import { useTheme } from '../contexts/ThemeContext';

// ── Toggle switch ─────────────────────────────────────────────────────────

function Toggle({
  checked,
  onChange,
  label,
  ariaLabel,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label?: string;
  ariaLabel?: string;
}) {
  return (
    <label className="flex items-center gap-3 cursor-pointer group" aria-label={ariaLabel}>
      <div className="relative">
        <button
          type="button"
          role="switch"
          aria-checked={checked}
          onClick={() => onChange(!checked)}
          className={`relative inline-flex h-6 w-11 flex-shrink-0 rounded-full border-2 border-transparent transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-primary ${
            checked ? 'bg-primary' : 'bg-surface-container-highest'
          }`}
        >
          <span
            className={`pointer-events-none inline-block h-5 w-5 rounded-full bg-white shadow transform transition-transform duration-200 ${
              checked ? 'translate-x-5' : 'translate-x-0'
            }`}
          />
        </button>
      </div>
      {label && <span className="text-sm font-medium text-on-surface">{label}</span>}
    </label>
  );
}

// ── Section wrapper ───────────────────────────────────────────────────────

const graphCardStyle: React.CSSProperties = {
  backgroundColor: '#f8f7ee',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 3,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.07)',
};

function SettingsSection({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="overflow-hidden mb-4" style={graphCardStyle}>
      <div className="px-6 py-5" style={{ borderBottom: '1px solid #e0d9c8' }}>
        <h2 className="font-semibold retro-heading">{title}</h2>
        {description && (
          <p className="text-sm mt-0.5 retro-label">{description}</p>
        )}
      </div>
      <div className="px-6 py-5">
        {children}
      </div>
    </section>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────

export const Settings = () => {
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  const [flashcardsGoal, setFlashcardsGoal] = useState(20);
  const [minutesGoal, setMinutesGoal] = useState(30);

  const [driveConnected, setDriveConnected] = useState<boolean | null>(null);
  const [disconnecting, setDisconnecting] = useState(false);

  const { theme, toggleTheme } = useTheme();

  useEffect(() => {
    api.getPreferences()
      .then(p => {
        setPrefs(p);
        setFlashcardsGoal(p.dailyFlashcardsGoal);
        setMinutesGoal(p.dailyStudyMinutesGoal);
      })
      .catch(() => setError('Failed to load preferences.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    api.checkDriveConnected()
      .then(({ connected }) => setDriveConnected(connected))
      .catch(() => setDriveConnected(false));
  }, []);

  const handleDisconnectDrive = async () => {
    if (!confirm('Disconnect Google Drive? This will delete your stored access tokens.')) return;
    setDisconnecting(true);
    try {
      await api.disconnectDrive();
      setDriveConnected(false);
    } catch {
      setError('Failed to disconnect Google Drive.');
    } finally {
      setDisconnecting(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setError('');
    try {
      const updated = await api.updatePreferences({
        dailyFlashcardsGoal: flashcardsGoal,
        dailyStudyMinutesGoal: minutesGoal,
      });
      setPrefs(updated);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch {
      setError('Failed to save preferences.');
    } finally {
      setSaving(false);
    }
  };

  // Suppress unused prefs warning
  void prefs;

  return (
    <Layout>
      <div className="max-w-2xl mx-auto">

        {/* Header */}
        <div className="mb-8">
          <p className="page-eyebrow">Preferences</p>
          <h1 className="page-title">Settings</h1>
        </div>

        {/* Appearance */}
        <SettingsSection
          title="Appearance"
          description="Choose your preferred interface theme."
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-surface-container-high flex items-center justify-center">
                <span className="material-symbols-outlined text-[18px] text-on-surface-variant">
                  {theme === 'dark' ? 'dark_mode' : 'light_mode'}
                </span>
              </div>
              <div>
                <p className="text-sm font-semibold text-on-surface">
                  {theme === 'dark' ? 'Dark mode' : 'Light mode'}
                </p>
                <p className="text-xs text-on-surface-variant">
                  {theme === 'dark' ? 'Dark backgrounds, easy on the eyes' : 'Clean light interface'}
                </p>
              </div>
            </div>
            <Toggle
              checked={theme === 'dark'}
              onChange={toggleTheme}
              ariaLabel="Toggle dark mode"
            />
          </div>
        </SettingsSection>

        {/* Study Goals */}
        <SettingsSection
          title="Daily Study Goals"
          description="Adjust your targets to match your schedule."
        >
          {loading ? (
            <div className="space-y-8">
              {[0, 1].map(i => (
                <div key={i} className="space-y-3">
                  <div className="skeleton h-4 w-40 rounded" />
                  <div className="skeleton h-3 rounded-full" />
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-8">
              {/* Flashcards slider */}
              <div>
                <div className="flex justify-between items-center mb-3">
                  <div>
                    <label
                      htmlFor="flashcards-goal"
                      className="text-xs font-bold uppercase tracking-wider text-on-surface-variant block"
                    >
                      Flashcards per day
                    </label>
                    <p className="text-xs text-on-surface-variant/60 mt-0.5">
                      Reviewed with spaced repetition
                    </p>
                  </div>
                  <span className="font-bold text-primary text-sm bg-primary/10 rounded-lg px-3 py-1.5">
                    {flashcardsGoal}
                  </span>
                </div>
                <input
                  id="flashcards-goal"
                  name="flashcards-goal"
                  type="range"
                  min={5}
                  max={200}
                  step={5}
                  value={flashcardsGoal}
                  onChange={e => setFlashcardsGoal(Number(e.target.value))}
                  className="w-full"
                />
                <div className="flex justify-between text-xs text-on-surface-variant/50 mt-1.5">
                  <span>5 — light</span>
                  <span>100 — intense</span>
                  <span>200 — cram mode</span>
                </div>
              </div>

              {/* Minutes slider */}
              <div>
                <div className="flex justify-between items-center mb-3">
                  <div>
                    <label
                      htmlFor="minutes-goal"
                      className="text-xs font-bold uppercase tracking-wider text-on-surface-variant block"
                    >
                      Study minutes per day
                    </label>
                    <p className="text-xs text-on-surface-variant/60 mt-0.5">
                      Total study time goal
                    </p>
                  </div>
                  <span className="font-bold text-primary text-sm bg-primary/10 rounded-lg px-3 py-1.5">
                    {minutesGoal >= 60
                      ? `${Math.floor(minutesGoal / 60)}h${minutesGoal % 60 > 0 ? ` ${minutesGoal % 60}m` : ''}`
                      : `${minutesGoal}m`}
                  </span>
                </div>
                <input
                  id="minutes-goal"
                  name="minutes-goal"
                  type="range"
                  min={5}
                  max={240}
                  step={5}
                  value={minutesGoal}
                  onChange={e => setMinutesGoal(Number(e.target.value))}
                  className="w-full"
                />
                <div className="flex justify-between text-xs text-on-surface-variant/50 mt-1.5">
                  <span>5m</span>
                  <span>2h</span>
                  <span>4h</span>
                </div>
              </div>

              {error && (
                <div className="flex items-center gap-2 text-sm text-error bg-error-container/20 border border-error/15 rounded-lg px-3 py-2.5">
                  <span className="material-symbols-outlined text-[16px]">error</span>
                  {error}
                </div>
              )}

              <div className="pt-2">
                <button
                  onClick={handleSave}
                  disabled={saving}
                  className="btn btn-primary btn-md"
                >
                  {saving ? (
                    <>
                      <span className="material-symbols-outlined text-[17px] animate-spin">progress_activity</span>
                      Saving…
                    </>
                  ) : saved ? (
                    <>
                      <span
                        className="material-symbols-outlined text-[17px]"
                        style={{ fontVariationSettings: "'FILL' 1" }}
                      >
                        check_circle
                      </span>
                      Saved!
                    </>
                  ) : (
                    <>
                      <span className="material-symbols-outlined text-[17px]">save</span>
                      Save Goals
                    </>
                  )}
                </button>
              </div>
            </div>
          )}
        </SettingsSection>

        {/* Integrations */}
        <SettingsSection title="Integrations" description="Manage connected third-party services.">
          <div className="flex items-center justify-between py-1">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-surface-container-high flex items-center justify-center">
                <span
                  className="material-symbols-outlined text-on-surface-variant text-[17px]"
                  style={{ fontVariationSettings: "'FILL' 1" }}
                >
                  add_to_drive
                </span>
              </div>
              <div>
                <p className="text-sm font-semibold text-on-surface">Google Drive</p>
                <p className="text-xs text-on-surface-variant">
                  {driveConnected === null
                    ? 'Checking…'
                    : driveConnected
                    ? 'Connected — read-only access'
                    : 'Not connected'}
                </p>
              </div>
            </div>
            {driveConnected ? (
              <button
                onClick={handleDisconnectDrive}
                disabled={disconnecting}
                className="btn btn-secondary btn-sm text-error hover:bg-error/5 border-error/20"
              >
                {disconnecting ? 'Disconnecting…' : 'Disconnect'}
              </button>
            ) : (
              <a href="/drive" className="btn btn-secondary btn-sm">
                Connect
              </a>
            )}
          </div>
        </SettingsSection>

        {/* About */}
        <SettingsSection title="About StudyForesight">
          <div className="flex items-center justify-between py-1">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-primary flex items-center justify-center">
                <span
                  className="material-symbols-outlined text-on-primary text-[17px]"
                  style={{ fontVariationSettings: "'FILL' 1" }}
                >
                  lightbulb
                </span>
              </div>
              <div>
                <p className="text-sm font-semibold text-on-surface">StudyForesight</p>
                <p className="text-xs text-on-surface-variant">AI-powered study platform</p>
              </div>
            </div>
            <span className="text-xs text-on-surface-variant/50 font-medium">v1.0</span>
          </div>
        </SettingsSection>

      </div>
    </Layout>
  );
};
