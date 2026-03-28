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
      className="modal-backdrop"
      onClick={(e) => { if (e.target === overlayRef.current) onClose(); }}
    >
      <div className="modal-content">
        <div className="flex justify-between items-center mb-5">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-xl bg-primary/10 flex items-center justify-center">
              <span className="material-symbols-outlined text-primary text-[17px]">support_agent</span>
            </div>
            <h2 className="text-base font-semibold text-on-surface">Contact Support</h2>
          </div>
          <button
            onClick={onClose}
            className="btn btn-ghost btn-sm p-1.5"
            aria-label="Close"
          >
            <span className="material-symbols-outlined text-[18px]">close</span>
          </button>
        </div>

        {submitted ? (
          <div className="text-center py-8">
            <div className="w-14 h-14 rounded-2xl bg-tertiary-container flex items-center justify-center mx-auto mb-4">
              <span
                className="material-symbols-outlined text-tertiary text-3xl"
                style={{ fontVariationSettings: "'FILL' 1" }}
              >
                check_circle
              </span>
            </div>
            <p className="font-semibold text-on-surface text-base">Ticket submitted!</p>
            <p className="text-sm text-on-surface-variant mt-1">We'll get back to you as soon as possible.</p>
            <button
              onClick={onClose}
              className="btn btn-primary btn-md mt-6"
            >
              Close
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="support-title"
                className="block text-xs font-bold uppercase tracking-wider text-on-surface-variant mb-1.5"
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
                className="input"
              />
            </div>
            <div>
              <label
                htmlFor="support-description"
                className="block text-xs font-bold uppercase tracking-wider text-on-surface-variant mb-1.5"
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
                className="input resize-none"
              />
              <p className="text-xs text-on-surface-variant/50 mt-1 text-right">
                {description.length}/2000
              </p>
            </div>

            {error && (
              <div className="flex items-center gap-2 text-sm text-error bg-error-container/20 border border-error/20 rounded-lg px-3 py-2">
                <span className="material-symbols-outlined text-[16px]">error</span>
                {error}
              </div>
            )}

            <div className="flex gap-3 pt-1">
              <button
                type="button"
                onClick={onClose}
                className="btn btn-secondary btn-md flex-1"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="btn btn-primary btn-md flex-1"
              >
                {submitting ? (
                  <>
                    <span className="material-symbols-outlined text-[16px] animate-spin">progress_activity</span>
                    Submitting…
                  </>
                ) : (
                  'Submit Ticket'
                )}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
