import { useState, useEffect } from 'react';
import { Layout } from '../components/Layout';
import { api } from '../lib/api';
import type { UserPreferences } from '../types/index';
import { useTheme } from '../contexts/ThemeContext';

export const Settings = () => {
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  const [flashcardsGoal, setFlashcardsGoal] = useState(20);
  const [minutesGoal, setMinutesGoal] = useState(30);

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

  const { theme, toggleTheme } = useTheme();

  // Suppress unused prefs warning — used to populate initial slider values
  void prefs;

  return (
    <Layout>
      <div className="max-w-2xl mx-auto">

        <header className="mb-10">
          <p className="font-inter text-xs uppercase tracking-widest text-primary/60 mb-2">Preferences</p>
          <h2 className="font-newsreader text-4xl font-bold text-on-surface">Settings</h2>
        </header>

        {/* Appearance */}
        <section className="bg-surface-container-low rounded-xl p-8 mb-6">
          <h3 className="font-newsreader text-xl font-semibold mb-1">Appearance</h3>
          <p className="text-sm text-slate-500 dark:text-slate-400 font-inter mb-6">
            Choose between light and dark interface.
          </p>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="material-symbols-outlined text-[20px] text-on-surface-variant">
                {theme === 'dark' ? 'dark_mode' : 'light_mode'}
              </span>
              <span className="text-sm font-semibold text-on-surface">
                {theme === 'dark' ? 'Dark Mode' : 'Light Mode'}
              </span>
            </div>
            <button
              onClick={toggleTheme}
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                theme === 'dark' ? 'bg-primary' : 'bg-slate-200'
              }`}
              role="switch"
              aria-checked={theme === 'dark'}
              aria-label="Toggle dark mode"
            >
              <span
                className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                  theme === 'dark' ? 'translate-x-6' : 'translate-x-1'
                }`}
              />
            </button>
          </div>
        </section>

        <section className="bg-surface-container-low rounded-xl p-8">
          <h3 className="font-newsreader text-xl font-semibold mb-1">Daily Study Goals</h3>
          <p className="text-sm text-slate-500 font-inter mb-6">
            Adjust your targets to match your schedule — ramp up during exam season.
          </p>

          {loading ? (
            <div className="space-y-6">
              {[0, 1].map(i => (
                <div key={i} className="space-y-2">
                  <div className="h-4 w-40 bg-slate-200 rounded animate-pulse" />
                  <div className="h-6 bg-slate-100 rounded-full animate-pulse" />
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-8">
              <div>
                <div className="flex justify-between items-center mb-2">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500 font-inter">
                    Flashcards per day
                  </label>
                  <span className="font-bold text-primary text-sm bg-primary/10 rounded-lg px-3 py-1 font-inter">
                    {flashcardsGoal}
                  </span>
                </div>
                <input
                  id="flashcards-goal"
                  name="flashcards-goal"
                  type="range" min={5} max={200} step={5}
                  value={flashcardsGoal}
                  onChange={e => setFlashcardsGoal(Number(e.target.value))}
                  className="w-full accent-primary"
                />
                <div className="flex justify-between text-xs text-slate-400 font-inter mt-1">
                  <span>5 – light</span><span>100 – intense</span><span>200 – cram</span>
                </div>
              </div>

              <div>
                <div className="flex justify-between items-center mb-2">
                  <label className="text-xs font-bold uppercase tracking-wider text-slate-500 font-inter">
                    Study minutes per day
                  </label>
                  <span className="font-bold text-primary text-sm bg-primary/10 rounded-lg px-3 py-1 font-inter">
                    {minutesGoal >= 60
                      ? `${Math.floor(minutesGoal / 60)}h${minutesGoal % 60 > 0 ? ` ${minutesGoal % 60}m` : ''}`
                      : `${minutesGoal}m`}
                  </span>
                </div>
                <input
                  id="minutes-goal"
                  name="minutes-goal"
                  type="range" min={5} max={240} step={5}
                  value={minutesGoal}
                  onChange={e => setMinutesGoal(Number(e.target.value))}
                  className="w-full accent-primary"
                />
                <div className="flex justify-between text-xs text-slate-400 font-inter mt-1">
                  <span>5m</span><span>2h</span><span>4h</span>
                </div>
              </div>

              {error && <p className="text-sm text-red-500 font-inter">{error}</p>}

              <button
                onClick={handleSave}
                disabled={saving}
                className="flex items-center gap-2 bg-primary text-on-primary px-6 py-3 rounded-xl text-sm font-bold hover:opacity-90 transition-all disabled:opacity-60"
              >
                {saving ? (
                  <><span className="material-symbols-outlined text-[18px] animate-spin">progress_activity</span>Saving…</>
                ) : saved ? (
                  <><span className="material-symbols-outlined text-[18px]">check_circle</span>Saved!</>
                ) : (
                  <><span className="material-symbols-outlined text-[18px]">save</span>Save Goals</>
                )}
              </button>
            </div>
          )}
        </section>

      </div>
    </Layout>
  );
};
