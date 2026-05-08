import { useState, useEffect } from 'react';
import { api } from '../../lib/api';
import type { StudyPack as StudyPackType, PackMember } from '../../types/index';

// ── Shared retro style constants ─────────────────────────────────────────────

export const graphCardStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-graph-bg)',
  backgroundImage: [
    'linear-gradient(rgba(99,102,241,0.12) 1px, transparent 1px)',
    'linear-gradient(to right, rgba(99,102,241,0.12) 1px, transparent 1px)',
  ].join(', '),
  backgroundSize: '24px 24px',
  border: '1px solid #e0d9c8',
  borderRadius: 3,
  boxShadow: '2px 3px 8px rgba(0,0,0,0.08)',
};

export const stickyYellowBtn: React.CSSProperties = {
  backgroundColor: 'var(--retro-sticky-yellow)',
  // Sticky yellow stays bright in both themes — text must always be dark
  // (var(--retro-ink) flips to cream in dark mode and goes invisible).
  color: 'var(--retro-on-sticky-yellow)',
  boxShadow: '2px 3px 0 rgba(0,0,0,0.18)',
  borderRadius: 3,
  fontFamily: "'Patrick Hand', cursive",
  fontWeight: 600,
  fontSize: '0.9rem',
  border: 'none',
  cursor: 'pointer',
  display: 'inline-flex',
  alignItems: 'center',
  gap: '0.4rem',
  padding: '0.5rem 1rem',
  transition: 'transform 150ms ease, box-shadow 150ms ease',
};

export const outlineBtn: React.CSSProperties = {
  backgroundColor: 'transparent',
  color: 'var(--retro-navy)',
  border: '1.5px solid #1a3a5c',
  borderRadius: 3,
  fontFamily: "'Patrick Hand', cursive",
  fontWeight: 600,
  fontSize: '0.9rem',
  cursor: 'pointer',
  display: 'inline-flex',
  alignItems: 'center',
  gap: '0.4rem',
  padding: '0.5rem 1rem',
  transition: 'background-color 150ms ease',
};

export const redBtn: React.CSSProperties = {
  backgroundColor: 'transparent',
  color: 'var(--retro-marker)',
  border: '1.5px solid #c0392b',
  borderRadius: 3,
  fontFamily: "'Patrick Hand', cursive",
  fontWeight: 600,
  fontSize: '0.82rem',
  cursor: 'pointer',
  display: 'inline-flex',
  alignItems: 'center',
  gap: '0.3rem',
  padding: '0.35rem 0.75rem',
  transition: 'background-color 150ms ease',
};

// ── Helpers ──────────────────────────────────────────────────────────────────

export function getInitials(email: string): string {
  const local = email.split('@')[0] ?? email;
  const parts = local.split(/[._-]/);
  const first = parts[0];
  const second = parts[1];
  if (first && second) return (first.charAt(0) + second.charAt(0)).toUpperCase();
  return email.slice(0, 2).toUpperCase();
}

export function copyToClipboard(text: string): void {
  navigator.clipboard.writeText(text).catch(() => {
    const el = document.createElement('textarea');
    el.value = text;
    document.body.appendChild(el);
    el.select();
    document.execCommand('copy');
    document.body.removeChild(el);
  });
}

// ── Modal overlay ────────────────────────────────────────────────────────────

export function ModalOverlay({
  onClose,
  children,
}: {
  onClose: () => void;
  children: React.ReactNode;
}) {
  // Close on Escape
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [onClose]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ backgroundColor: 'rgba(28,20,16,0.55)', backdropFilter: 'blur(2px)' }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {children}
    </div>
  );
}

// ── Create Pack modal ─────────────────────────────────────────────────────────

export function CreatePackModal({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (pack: StudyPackType) => void;
}) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const pack = await api.createStudyPack({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      onCreated(pack);
    } catch {
      setError('Failed to create pack. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    width: '100%',
    padding: '0.5rem 0.75rem',
    border: '1.5px solid #d4cdb8',
    borderRadius: 3,
    backgroundColor: 'var(--retro-cream)',
    color: 'var(--retro-ink)',
    fontFamily: "'Patrick Hand', cursive",
    fontSize: '0.95rem',
    outline: 'none',
    transition: 'border-color 150ms ease',
  };

  return (
    <ModalOverlay onClose={onClose}>
      <div
        style={{ ...graphCardStyle, width: '100%', maxWidth: 440, transform: 'rotate(-0.5deg)' }}
        className="p-6"
      >
        <div className="flex items-center justify-between mb-5">
          <h2
            style={{
              fontFamily: "'Kalam', cursive",
              fontWeight: 700,
              fontSize: '1.4rem',
              color: 'var(--retro-navy)',
            }}
          >
            Create a Pack
          </h2>
          <button
            onClick={onClose}
            aria-label="Close modal"
            style={{
              cursor: 'pointer',
              background: 'none',
              border: 'none',
              color: 'var(--retro-muted)',
              padding: 4,
            }}
            className="hover:opacity-70 transition-opacity"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {error && (
          <p
            className="mb-4 text-sm px-3 py-2 rounded"
            style={{
              backgroundColor: '#fee2e2',
              color: '#991b1b',
              border: '1px solid #fca5a5',
              fontFamily: "'Patrick Hand', cursive",
            }}
          >
            {error}
          </p>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="pack-name"
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: '0.85rem',
                color: 'var(--retro-ink-light)',
                display: 'block',
                marginBottom: 4,
              }}
            >
              Pack Name <span style={{ color: 'var(--retro-marker)' }}>*</span>
            </label>
            <input
              id="pack-name"
              type="text"
              required
              maxLength={60}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Biology Study Squad"
              style={inputStyle}
              onFocus={(e) => {
                e.currentTarget.style.borderColor = 'var(--retro-navy)';
              }}
              onBlur={(e) => {
                e.currentTarget.style.borderColor = 'var(--retro-tan)';
              }}
            />
          </div>
          <div>
            <label
              htmlFor="pack-description"
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: '0.85rem',
                color: 'var(--retro-ink-light)',
                display: 'block',
                marginBottom: 4,
              }}
            >
              Description{' '}
              <span style={{ color: 'var(--retro-muted)', fontSize: '0.8rem' }}>(optional)</span>
            </label>
            <textarea
              id="pack-description"
              rows={3}
              maxLength={200}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="What are you studying together?"
              style={{ ...inputStyle, resize: 'vertical', minHeight: 72 }}
              onFocus={(e) => {
                e.currentTarget.style.borderColor = 'var(--retro-navy)';
              }}
              onBlur={(e) => {
                e.currentTarget.style.borderColor = 'var(--retro-tan)';
              }}
            />
          </div>
          <div className="flex gap-3 pt-1">
            <button
              type="submit"
              disabled={loading || !name.trim()}
              style={{
                ...stickyYellowBtn,
                flex: 1,
                justifyContent: 'center',
                opacity: loading || !name.trim() ? 0.6 : 1,
              }}
            >
              {loading ? (
                <>
                  <span className="material-symbols-outlined text-[16px] animate-spin">
                    progress_activity
                  </span>
                  Creating…
                </>
              ) : (
                <>
                  <span className="material-symbols-outlined text-[16px]">add</span>
                  Create Pack
                </>
              )}
            </button>
            <button type="button" onClick={onClose} style={outlineBtn}>
              Cancel
            </button>
          </div>
        </form>
      </div>
    </ModalOverlay>
  );
}

// ── Join Pack modal ───────────────────────────────────────────────────────────

export function JoinPackModal({
  onClose,
  onJoined,
}: {
  onClose: () => void;
  onJoined: (pack: StudyPackType) => void;
}) {
  const [code, setCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (code.trim().length !== 8) return;
    setLoading(true);
    setError(null);
    try {
      const pack = await api.joinStudyPack(code.trim().toUpperCase());
      onJoined(pack);
    } catch {
      setError('Invalid invite code or pack not found.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <ModalOverlay onClose={onClose}>
      <div
        style={{ ...graphCardStyle, width: '100%', maxWidth: 380, transform: 'rotate(0.5deg)' }}
        className="p-6"
      >
        <div className="flex items-center justify-between mb-5">
          <h2
            style={{
              fontFamily: "'Kalam', cursive",
              fontWeight: 700,
              fontSize: '1.4rem',
              color: 'var(--retro-navy)',
            }}
          >
            Join a Pack
          </h2>
          <button
            onClick={onClose}
            aria-label="Close modal"
            style={{
              cursor: 'pointer',
              background: 'none',
              border: 'none',
              color: 'var(--retro-muted)',
              padding: 4,
            }}
            className="hover:opacity-70 transition-opacity"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {error && (
          <p
            className="mb-4 text-sm px-3 py-2 rounded"
            style={{
              backgroundColor: '#fee2e2',
              color: '#991b1b',
              border: '1px solid #fca5a5',
              fontFamily: "'Patrick Hand', cursive",
            }}
          >
            {error}
          </p>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="invite-code"
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: '0.85rem',
                color: 'var(--retro-ink-light)',
                display: 'block',
                marginBottom: 4,
              }}
            >
              Invite Code <span style={{ color: 'var(--retro-marker)' }}>*</span>
            </label>
            <input
              id="invite-code"
              type="text"
              required
              maxLength={8}
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}
              placeholder="ABCD1234"
              style={{
                width: '100%',
                padding: '0.6rem 0.75rem',
                border: '1.5px solid #d4cdb8',
                borderRadius: 3,
                backgroundColor: 'var(--retro-cream)',
                color: 'var(--retro-ink)',
                fontFamily: "'Patrick Hand', cursive",
                fontSize: '1.3rem',
                letterSpacing: '0.2em',
                outline: 'none',
                textAlign: 'center',
                transition: 'border-color 150ms ease',
              }}
              onFocus={(e) => {
                e.currentTarget.style.borderColor = 'var(--retro-navy)';
              }}
              onBlur={(e) => {
                e.currentTarget.style.borderColor = 'var(--retro-tan)';
              }}
            />
            <p
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: '0.78rem',
                color: 'var(--retro-muted)',
                marginTop: 4,
              }}
            >
              Enter the 8-character code shared by your pack leader.
            </p>
          </div>
          <div className="flex gap-3 pt-1">
            <button
              type="submit"
              disabled={loading || code.trim().length !== 8}
              style={{
                ...stickyYellowBtn,
                flex: 1,
                justifyContent: 'center',
                opacity: loading || code.trim().length !== 8 ? 0.6 : 1,
              }}
            >
              {loading ? (
                <>
                  <span className="material-symbols-outlined text-[16px] animate-spin">
                    progress_activity
                  </span>
                  Joining…
                </>
              ) : (
                <>
                  <span className="material-symbols-outlined text-[16px]">group_add</span>
                  Join Pack
                </>
              )}
            </button>
            <button type="button" onClick={onClose} style={outlineBtn}>
              Cancel
            </button>
          </div>
        </form>
      </div>
    </ModalOverlay>
  );
}

// ── Member avatar ─────────────────────────────────────────────────────────────

export function MemberAvatar({ member, size = 28 }: { member: PackMember; size?: number }) {
  return (
    <div
      title={`${member.email} — ${member.hasStudiedToday ? 'Studied today' : 'Not yet today'}`}
      style={{ position: 'relative', flexShrink: 0, width: size, height: size }}
    >
      <div
        style={{
          width: size,
          height: size,
          borderRadius: '50%',
          backgroundColor: 'var(--retro-sticky-blue)',
          color: 'var(--retro-navy)',
          fontFamily: "'Patrick Hand', cursive",
          fontSize: size * 0.38,
          fontWeight: 700,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          border: '1.5px solid #e0d9c8',
        }}
      >
        {getInitials(member.email)}
      </div>
      <div
        aria-label={member.hasStudiedToday ? 'Studied today' : 'Has not studied today'}
        style={{
          position: 'absolute',
          bottom: 0,
          right: 0,
          width: size * 0.35,
          height: size * 0.35,
          borderRadius: '50%',
          backgroundColor: member.hasStudiedToday ? '#16a34a' : 'var(--retro-marker)',
          border: '1.5px solid #f8f7ee',
        }}
      />
    </div>
  );
}

// ── Pack card ─────────────────────────────────────────────────────────────────

export function PackCard({
  pack,
  onSelect,
  onDelete,
  onLeave,
  copiedCode,
  onCopy,
}: {
  pack: StudyPackType;
  onSelect: () => void;
  onDelete: () => void;
  onLeave: () => void;
  copiedCode: string | null;
  onCopy: (code: string) => void;
}) {
  const streakActive = pack.currentStreak > 0;
  const isOwner = pack.myRole === 'owner';

  const cardRotation = pack.packId
    ? ((parseInt(pack.packId.replace(/\D/g, '').slice(-3) || '0', 10) % 3) - 1) * 0.6
    : 0;

  return (
    <article
      className="sticky-wiggle"
      style={{
        ...graphCardStyle,
        transform: `rotate(${cardRotation}deg)`,
        transition: 'transform 200ms ease, box-shadow 200ms ease',
        cursor: 'pointer',
        position: 'relative',
        overflow: 'hidden',
      }}
      onClick={onSelect}
      tabIndex={0}
      role="button"
      aria-label={`View details for ${pack.name}`}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onSelect();
        }
      }}
    >
      {/* Tape strip at top */}
      <div
        aria-hidden="true"
        style={{
          position: 'absolute',
          top: -7,
          left: '50%',
          transform: 'translateX(-50%)',
          width: 52,
          height: 16,
          backgroundColor: 'rgba(254,240,138,0.75)',
          borderRadius: 2,
          boxShadow: '0 1px 3px rgba(0,0,0,0.1)',
        }}
      />

      <div className="p-5 pt-6">
        {/* Pack name */}
        <h3
          style={{
            fontFamily: "'Kalam', cursive",
            fontWeight: 700,
            fontSize: '1.25rem',
            color: 'var(--retro-navy)',
            marginBottom: 4,
            lineHeight: 1.2,
          }}
        >
          {pack.name}
        </h3>
        {pack.description && (
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.82rem',
              color: 'var(--retro-ink-light)',
              marginBottom: 8,
              opacity: 0.8,
              lineHeight: 1.4,
            }}
          >
            {pack.description}
          </p>
        )}

        {/* Streak display */}
        <div className="flex items-center gap-3 my-3">
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 6,
              padding: '4px 12px',
              borderRadius: 3,
              backgroundColor: streakActive ? '#1e3320' : 'var(--retro-sticky-pink)',
              color: streakActive ? 'var(--retro-cream)' : 'var(--retro-ink)',
              fontFamily: "'Kalam', cursive",
              fontWeight: 700,
              fontSize: '1.5rem',
              boxShadow: streakActive ? 'inset 0 1px 0 rgba(255,255,255,0.06)' : 'none',
            }}
          >
            <span
              className="material-symbols-outlined text-[20px]"
              style={{
                color: streakActive ? '#fbbf24' : 'var(--retro-marker)',
                fontVariationSettings: "'FILL' 1",
              }}
            >
              local_fire_department
            </span>
            {pack.currentStreak}
          </div>
          <div
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.8rem',
              color: 'var(--retro-ink-light)',
            }}
          >
            <div>{streakActive ? 'day streak' : 'streak broken'}</div>
            <div style={{ color: 'var(--retro-muted)' }}>best: {pack.longestStreak}d</div>
          </div>
        </div>

        {/* Badges row */}
        <div className="flex items-center gap-2 flex-wrap mb-3">
          {/* Member count */}
          <span
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
              padding: '2px 8px',
              backgroundColor: 'var(--retro-sticky-blue)',
              color: 'var(--retro-navy)',
              borderRadius: 3,
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.78rem',
              fontWeight: 700,
            }}
          >
            <span
              className="material-symbols-outlined text-[13px]"
              style={{ fontVariationSettings: "'FILL' 1" }}
            >
              group
            </span>
            {pack.memberCount} member{pack.memberCount !== 1 ? 's' : ''}
          </span>

          {/* Invite code */}
          <button
            onClick={(e) => {
              e.stopPropagation();
              onCopy(pack.inviteCode);
            }}
            aria-label={`Copy invite code ${pack.inviteCode}`}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 4,
              padding: '2px 8px',
              backgroundColor:
                copiedCode === pack.inviteCode ? '#bbf7d0' : 'var(--retro-sticky-yellow)',
              color: copiedCode === pack.inviteCode ? '#14532d' : 'var(--retro-on-sticky-yellow)',
              borderRadius: 3,
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.78rem',
              fontWeight: 700,
              border: 'none',
              cursor: 'pointer',
              boxShadow: '1px 1px 0 rgba(0,0,0,0.12)',
              letterSpacing: '0.06em',
              transition: 'background-color 200ms ease',
            }}
          >
            <span className="material-symbols-outlined text-[12px]">
              {copiedCode === pack.inviteCode ? 'check' : 'content_copy'}
            </span>
            {copiedCode === pack.inviteCode ? 'Copied!' : pack.inviteCode}
          </button>
        </div>

        {/* Member avatars */}
        {pack.members && pack.members.length > 0 && (
          <div className="flex items-center gap-1.5 mb-4" aria-label="Pack members">
            {pack.members.slice(0, 7).map((m) => (
              <MemberAvatar key={m.userId} member={m} size={28} />
            ))}
            {pack.members.length > 7 && (
              <div
                style={{
                  width: 28,
                  height: 28,
                  borderRadius: '50%',
                  backgroundColor: 'var(--retro-paper-darker)',
                  color: 'var(--retro-ink-light)',
                  fontFamily: "'Patrick Hand', cursive",
                  fontSize: 10,
                  fontWeight: 700,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  border: '1.5px solid #e0d9c8',
                }}
              >
                +{pack.members.length - 7}
              </div>
            )}
          </div>
        )}

        {/* Footer actions */}
        <div
          className="flex items-center justify-between pt-3"
          style={{ borderTop: '1px dashed #d4cdb8' }}
          onClick={(e) => e.stopPropagation()}
        >
          <button
            onClick={(e) => {
              e.stopPropagation();
              onSelect();
            }}
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.83rem',
              color: 'var(--retro-navy)',
              background: 'none',
              border: 'none',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 4,
              padding: '4px 0',
              textDecoration: 'underline',
              textDecorationStyle: 'dotted',
              textUnderlineOffset: 3,
            }}
          >
            <span className="material-symbols-outlined text-[14px]">open_in_new</span>
            View details
          </button>

          {isOwner ? (
            <button
              onClick={(e) => {
                e.stopPropagation();
                onDelete();
              }}
              style={redBtn}
              aria-label={`Delete pack ${pack.name}`}
            >
              <span className="material-symbols-outlined text-[14px]">delete</span>
              Delete
            </button>
          ) : (
            <button
              onClick={(e) => {
                e.stopPropagation();
                onLeave();
              }}
              style={redBtn}
              aria-label={`Leave pack ${pack.name}`}
            >
              <span className="material-symbols-outlined text-[14px]">exit_to_app</span>
              Leave
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

// ── Pack skeleton card ────────────────────────────────────────────────────────

export function PackCardSkeleton() {
  return (
    <div style={{ ...graphCardStyle, padding: '1.5rem' }}>
      <div className="skeleton h-6 w-3/5 mb-2 rounded" />
      <div className="skeleton h-4 w-4/5 mb-4 rounded" />
      <div className="skeleton h-12 w-28 mb-3 rounded" />
      <div className="flex gap-2 mb-3">
        <div className="skeleton h-5 w-20 rounded" />
        <div className="skeleton h-5 w-16 rounded" />
      </div>
      <div className="flex gap-1.5 mb-4">
        {[1, 2, 3].map((i) => (
          <div key={i} className="skeleton rounded-full" style={{ width: 28, height: 28 }} />
        ))}
      </div>
      <div
        className="skeleton h-4 w-full rounded mt-2"
        style={{ borderTop: '1px dashed #d4cdb8' }}
      />
    </div>
  );
}

// ── Pack detail panel ─────────────────────────────────────────────────────────

export function PackDetailPanel({
  pack,
  onClose,
  onRefresh,
  onDelete,
  onLeave,
}: {
  pack: StudyPackType;
  onClose: () => void;
  onRefresh: () => Promise<void>;
  onDelete: () => void;
  onLeave: () => void;
}) {
  const [refreshing, setRefreshing] = useState(false);
  const [copied, setCopied] = useState(false);
  const isOwner = pack.myRole === 'owner';
  const studiedCount = pack.members.filter((m) => m.hasStudiedToday).length;

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  const handleCopy = () => {
    copyToClipboard(pack.inviteCode);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <aside
      aria-label={`Details for ${pack.name}`}
      style={{
        ...graphCardStyle,
        height: '100%',
        overflowY: 'auto',
        position: 'sticky',
        top: 80,
        maxHeight: 'calc(100vh - 100px)',
      }}
    >
      <div className="p-5">
        {/* Panel header */}
        <div className="flex items-start justify-between mb-4">
          <div>
            <h2
              style={{
                fontFamily: "'Kalam', cursive",
                fontWeight: 700,
                fontSize: '1.3rem',
                color: 'var(--retro-navy)',
                lineHeight: 1.2,
              }}
            >
              {pack.name}
            </h2>
            {pack.description && (
              <p
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  fontSize: '0.82rem',
                  color: 'var(--retro-ink-light)',
                  marginTop: 2,
                }}
              >
                {pack.description}
              </p>
            )}
          </div>
          <button
            onClick={onClose}
            aria-label="Close details panel"
            style={{
              cursor: 'pointer',
              background: 'none',
              border: 'none',
              color: 'var(--retro-muted)',
              padding: 4,
              flexShrink: 0,
            }}
            className="hover:opacity-70 transition-opacity"
          >
            <span className="material-symbols-outlined text-[20px]">close</span>
          </button>
        </div>

        {/* Streak summary */}
        <div
          style={{
            backgroundColor: pack.currentStreak > 0 ? '#1e3320' : 'var(--retro-sticky-pink)',
            borderRadius: 3,
            padding: '12px 16px',
            marginBottom: 16,
          }}
        >
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span
                className="material-symbols-outlined text-[22px]"
                style={{
                  color: pack.currentStreak > 0 ? '#fbbf24' : 'var(--retro-marker)',
                  fontVariationSettings: "'FILL' 1",
                }}
              >
                local_fire_department
              </span>
              <div>
                <p
                  style={{
                    fontFamily: "'Kalam', cursive",
                    fontWeight: 700,
                    fontSize: '1.8rem',
                    color: pack.currentStreak > 0 ? 'var(--retro-cream)' : 'var(--retro-ink)',
                    lineHeight: 1,
                  }}
                >
                  {pack.currentStreak}
                </p>
                <p
                  style={{
                    fontFamily: "'Patrick Hand', cursive",
                    fontSize: '0.8rem',
                    color:
                      pack.currentStreak > 0 ? 'rgba(250,249,240,0.75)' : 'var(--retro-ink-light)',
                  }}
                >
                  day streak
                </p>
              </div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <p
                style={{
                  fontFamily: "'Kalam', cursive",
                  fontWeight: 700,
                  fontSize: '1.2rem',
                  color:
                    pack.currentStreak > 0 ? 'rgba(250,249,240,0.9)' : 'var(--retro-ink-light)',
                }}
              >
                {pack.longestStreak}
              </p>
              <p
                style={{
                  fontFamily: "'Patrick Hand', cursive",
                  fontSize: '0.75rem',
                  color: pack.currentStreak > 0 ? 'rgba(250,249,240,0.6)' : 'var(--retro-muted)',
                }}
              >
                best streak
              </p>
            </div>
          </div>
        </div>

        {/* Today's progress */}
        <div
          className="mb-4 p-3"
          style={{
            backgroundColor: 'var(--retro-paper-dark)',
            border: '1px solid #e0d9c8',
            borderRadius: 3,
          }}
        >
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.82rem',
              color: 'var(--retro-ink-light)',
              marginBottom: 6,
              fontWeight: 700,
            }}
          >
            Today's Progress
          </p>
          <div className="flex items-center gap-2">
            <div
              style={{
                flex: 1,
                height: 8,
                backgroundColor: '#e0d9c8',
                borderRadius: 4,
                overflow: 'hidden',
              }}
            >
              <div
                style={{
                  height: '100%',
                  width: `${pack.memberCount > 0 ? (studiedCount / pack.memberCount) * 100 : 0}%`,
                  backgroundColor:
                    studiedCount === pack.memberCount ? '#16a34a' : 'var(--retro-navy)',
                  borderRadius: 4,
                  transition: 'width 400ms ease',
                }}
              />
            </div>
            <span
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: '0.78rem',
                color: 'var(--retro-ink-light)',
                whiteSpace: 'nowrap',
              }}
            >
              {studiedCount}/{pack.memberCount}
            </span>
          </div>
        </div>

        {/* Member list */}
        <div className="mb-4">
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.82rem',
              color: 'var(--retro-ink-light)',
              marginBottom: 8,
              fontWeight: 700,
            }}
          >
            Members
          </p>
          <div className="space-y-2">
            {pack.members.map((member) => (
              <div
                key={member.userId}
                className="flex items-center gap-3"
                style={{
                  padding: '7px 10px',
                  backgroundColor: 'var(--retro-cream)',
                  border: '1px solid #e0d9c8',
                  borderRadius: 3,
                }}
              >
                <MemberAvatar member={member} size={32} />
                <div className="flex-1 min-w-0">
                  <p
                    style={{
                      fontFamily: "'Patrick Hand', cursive",
                      fontSize: '0.87rem',
                      color: 'var(--retro-ink)',
                      fontWeight: 600,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {member.email}
                  </p>
                </div>
                {/* Role badge */}
                <span
                  style={{
                    padding: '2px 7px',
                    backgroundColor:
                      member.role === 'owner'
                        ? 'var(--retro-sticky-yellow)'
                        : 'var(--retro-sticky-blue)',
                    color:
                      member.role === 'owner'
                        ? 'var(--retro-on-sticky-yellow)'
                        : 'var(--retro-on-sticky-blue)',
                    borderRadius: 3,
                    fontFamily: "'Patrick Hand', cursive",
                    fontSize: '0.72rem',
                    fontWeight: 700,
                    whiteSpace: 'nowrap',
                    flexShrink: 0,
                  }}
                >
                  {member.role === 'owner' ? 'Owner' : 'Member'}
                </span>
                {/* Studied today */}
                <span
                  aria-label={member.hasStudiedToday ? 'Studied today' : 'Not yet today'}
                  style={{ flexShrink: 0 }}
                >
                  {member.hasStudiedToday ? (
                    <span
                      className="material-symbols-outlined text-[16px]"
                      style={{ color: '#16a34a', fontVariationSettings: "'FILL' 1" }}
                    >
                      check_circle
                    </span>
                  ) : (
                    <span
                      className="material-symbols-outlined text-[16px]"
                      style={{ color: 'var(--retro-marker)', fontVariationSettings: "'FILL' 1" }}
                    >
                      cancel
                    </span>
                  )}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Invite code — the panel surface stays light yellow in both
            themes (it's a "post-it" affordance), so all foreground
            elements use always-dark on-color tokens rather than
            following the page ink, which would flip cream-on-yellow
            and become unreadable in dark mode. */}
        <div
          className="mb-4 p-3"
          style={{ backgroundColor: '#fef9c3', border: '1px dashed #d4cdb8', borderRadius: 3 }}
        >
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.78rem',
              color: 'var(--retro-on-sticky-yellow)',
              opacity: 0.7,
              marginBottom: 4,
            }}
          >
            Invite Code
          </p>
          <div className="flex items-center gap-2">
            <span
              style={{
                fontFamily: "'Patrick Hand', cursive",
                fontSize: '1.4rem',
                fontWeight: 700,
                color: 'var(--retro-on-sticky-yellow)',
                letterSpacing: '0.18em',
                flex: 1,
              }}
            >
              {pack.inviteCode}
            </span>
            <button
              onClick={handleCopy}
              aria-label="Copy invite code"
              style={{
                ...stickyYellowBtn,
                padding: '5px 10px',
                fontSize: '0.8rem',
                backgroundColor: copied ? '#bbf7d0' : 'var(--retro-sticky-yellow)',
                color: copied ? '#14532d' : 'var(--retro-on-sticky-yellow)',
              }}
            >
              <span className="material-symbols-outlined text-[14px]">
                {copied ? 'check' : 'content_copy'}
              </span>
              {copied ? 'Copied!' : 'Copy'}
            </button>
          </div>
        </div>

        {/* Actions */}
        <div className="flex flex-col gap-2">
          <button
            onClick={handleRefresh}
            disabled={refreshing}
            style={{
              ...outlineBtn,
              width: '100%',
              justifyContent: 'center',
              opacity: refreshing ? 0.7 : 1,
            }}
          >
            {refreshing ? (
              <>
                <span className="material-symbols-outlined text-[16px] animate-spin">
                  progress_activity
                </span>
                Refreshing…
              </>
            ) : (
              <>
                <span className="material-symbols-outlined text-[16px]">refresh</span>
                Refresh Streak
              </>
            )}
          </button>

          {isOwner ? (
            <button
              onClick={onDelete}
              style={{ ...redBtn, width: '100%', justifyContent: 'center', padding: '0.5rem' }}
            >
              <span className="material-symbols-outlined text-[15px]">delete</span>
              Delete Pack
            </button>
          ) : (
            <button
              onClick={onLeave}
              style={{ ...redBtn, width: '100%', justifyContent: 'center', padding: '0.5rem' }}
            >
              <span className="material-symbols-outlined text-[15px]">exit_to_app</span>
              Leave Pack
            </button>
          )}
        </div>
      </div>
    </aside>
  );
}

// ── Empty state ───────────────────────────────────────────────────────────────

export function EmptyState({
  onCreateClick,
  onJoinClick,
}: {
  onCreateClick: () => void;
  onJoinClick: () => void;
}) {
  return (
    <div
      style={{
        backgroundColor: '#1e3320',
        borderRadius: 4,
        padding: '3rem 2rem',
        textAlign: 'center',
        boxShadow: '3px 4px 12px rgba(0,0,0,0.15)',
      }}
    >
      <div
        style={{
          width: 72,
          height: 72,
          borderRadius: '50%',
          backgroundColor: 'rgba(250,249,240,0.08)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          margin: '0 auto 16px',
          border: '2px dashed rgba(250,249,240,0.25)',
        }}
        aria-hidden="true"
      >
        <span
          className="material-symbols-outlined text-[36px]"
          style={{ color: 'rgba(250,249,240,0.6)', fontVariationSettings: "'FILL' 1" }}
        >
          group
        </span>
      </div>
      <h3
        style={{
          fontFamily: "'Kalam', cursive",
          fontWeight: 700,
          fontSize: '1.4rem',
          color: 'var(--retro-cream)',
          marginBottom: 8,
        }}
      >
        Your pack is empty
      </h3>
      <p
        style={{
          fontFamily: "'Patrick Hand', cursive",
          fontSize: '0.95rem',
          color: 'rgba(250,249,240,0.7)',
          marginBottom: 24,
          maxWidth: 320,
          margin: '0 auto 24px',
          lineHeight: 1.5,
        }}
      >
        Create one or join a friend's pack. Study together — every day. No excuses.
      </p>
      <div className="flex items-center justify-center gap-3 flex-wrap">
        <button onClick={onCreateClick} style={stickyYellowBtn}>
          <span className="material-symbols-outlined text-[16px]">add</span>
          Create Pack
        </button>
        <button
          onClick={onJoinClick}
          style={{
            ...outlineBtn,
            color: 'rgba(250,249,240,0.85)',
            borderColor: 'rgba(250,249,240,0.4)',
          }}
        >
          <span className="material-symbols-outlined text-[16px]">group_add</span>
          Join Pack
        </button>
      </div>
    </div>
  );
}

// ── Confirm delete/leave modal ────────────────────────────────────────────────

export function ConfirmModal({
  title,
  message,
  confirmLabel,
  onConfirm,
  onClose,
  loading,
}: {
  title: string;
  message: string;
  confirmLabel: string;
  onConfirm: () => void;
  onClose: () => void;
  loading: boolean;
}) {
  return (
    <ModalOverlay onClose={onClose}>
      <div
        style={{ ...graphCardStyle, width: '100%', maxWidth: 360, transform: 'rotate(0.3deg)' }}
        className="p-6"
      >
        <h2
          style={{
            fontFamily: "'Kalam', cursive",
            fontWeight: 700,
            fontSize: '1.2rem',
            color: 'var(--retro-marker)',
            marginBottom: 8,
          }}
        >
          {title}
        </h2>
        <p
          style={{
            fontFamily: "'Patrick Hand', cursive",
            fontSize: '0.92rem',
            color: 'var(--retro-ink-light)',
            marginBottom: 20,
            lineHeight: 1.5,
          }}
        >
          {message}
        </p>
        <div className="flex gap-3">
          <button
            onClick={onConfirm}
            disabled={loading}
            style={{
              ...redBtn,
              flex: 1,
              justifyContent: 'center',
              padding: '0.5rem',
              backgroundColor: loading ? 'transparent' : '#fee2e2',
              opacity: loading ? 0.7 : 1,
            }}
          >
            {loading ? (
              <span className="material-symbols-outlined text-[15px] animate-spin">
                progress_activity
              </span>
            ) : null}
            {confirmLabel}
          </button>
          <button
            type="button"
            onClick={onClose}
            style={{ ...outlineBtn, flex: 1, justifyContent: 'center' }}
          >
            Cancel
          </button>
        </div>
      </div>
    </ModalOverlay>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────
