import { useState, useRef, useEffect } from 'react';
import { api } from '../lib/api';

interface SupportModalProps {
  onClose: () => void;
}

export function SupportModal({ onClose }: SupportModalProps) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState('');
  const overlayRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [onClose]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (title.trim().length < 5) {
      setError('Subject must be at least 5 characters.');
      return;
    }
    if (description.trim().length < 10) {
      setError('Details must be at least 10 characters.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      await api.createSupportTicket(title.trim(), description.trim());
      setSubmitted(true);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message :
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(message || 'Failed to submit ticket. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      ref={overlayRef}
      className="fixed inset-0 bg-black/50 z-[100] flex items-center justify-center p-4"
      onClick={(e) => { if (e.target === overlayRef.current) onClose(); }}
    >
      <div className="bg-white dark:bg-surface-container w-full max-w-md rounded-2xl shadow-2xl p-6">
        <div className="flex justify-between items-center mb-5">
          <h2 className="font-newsreader text-xl font-bold text-on-surface">Contact Support</h2>
          <button
            onClick={onClose}
            className="p-1 text-slate-400 hover:text-on-surface rounded-lg transition-colors"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {submitted ? (
          <div className="text-center py-6">
            <span className="material-symbols-outlined text-5xl text-green-500 block mb-3">check_circle</span>
            <p className="font-semibold text-on-surface">Ticket submitted!</p>
            <p className="text-sm text-slate-500 font-inter mt-1">We'll get back to you soon.</p>
            <button
              onClick={onClose}
              className="mt-5 bg-primary text-on-primary px-6 py-2 rounded-xl text-sm font-bold hover:opacity-90 transition-all"
            >
              Close
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="support-title"
                className="block text-xs font-bold uppercase tracking-wider text-slate-500 font-inter mb-1"
              >
                Subject
              </label>
              <input
                id="support-title"
                name="support-title"
                type="text"
                value={title}
                onChange={e => setTitle(e.target.value)}
                placeholder="Brief description of your issue"
                maxLength={100}
                className="block w-full px-3 py-2 rounded-lg bg-surface-container-low border-0 outline-none focus:ring-1 focus:ring-primary/30 text-sm font-inter"
              />
            </div>
            <div>
              <label
                htmlFor="support-description"
                className="block text-xs font-bold uppercase tracking-wider text-slate-500 font-inter mb-1"
              >
                Details
              </label>
              <textarea
                id="support-description"
                name="support-description"
                value={description}
                onChange={e => setDescription(e.target.value)}
                placeholder="Please describe what happened and what you expected..."
                rows={5}
                maxLength={2000}
                className="block w-full px-3 py-2 rounded-lg bg-surface-container-low border-0 outline-none focus:ring-1 focus:ring-primary/30 text-sm font-inter resize-none"
              />
              <p className="text-xs text-slate-400 font-inter mt-1 text-right">
                {description.length}/2000
              </p>
            </div>

            {error && (
              <p className="text-sm text-red-600 font-inter">{error}</p>
            )}

            <div className="flex gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="flex-1 py-2.5 rounded-xl text-sm font-bold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-all"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="flex-1 py-2.5 rounded-xl text-sm font-bold bg-primary text-on-primary hover:opacity-90 transition-all disabled:opacity-60"
              >
                {submitting ? 'Submitting…' : 'Submit Ticket'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
