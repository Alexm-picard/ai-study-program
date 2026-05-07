import { useEffect, useState, useCallback } from 'react';
import { Layout } from '../components/Layout';
import { api } from '../lib/api';
import type { StudyPack as StudyPackType } from '../types/index';
import {
  CreatePackModal,
  JoinPackModal,
  PackCard,
  PackCardSkeleton,
  PackDetailPanel,
  EmptyState,
  ConfirmModal,
  copyToClipboard,
  stickyYellowBtn,
  outlineBtn,
} from '../features/study-pack/index';

export function StudyPack() {
  const [packs, setPacks] = useState<StudyPackType[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedPack, setSelectedPack] = useState<StudyPackType | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [showJoin, setShowJoin] = useState(false);

  const [confirmAction, setConfirmAction] = useState<{
    type: 'delete' | 'leave';
    pack: StudyPackType;
  } | null>(null);
  const [confirmLoading, setConfirmLoading] = useState(false);

  const [copiedCode, setCopiedCode] = useState<string | null>(null);

  const loadPacks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getStudyPacks();
      setPacks(data);
    } catch {
      setError('Could not load your packs. Please refresh to try again.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPacks();
  }, [loadPacks]);

  const handleCreated = (pack: StudyPackType) => {
    setPacks((prev) => [pack, ...prev]);
    setShowCreate(false);
    setSelectedPack(pack);
  };

  const handleJoined = (pack: StudyPackType) => {
    setPacks((prev) => [pack, ...prev]);
    setShowJoin(false);
    setSelectedPack(pack);
  };

  const handleCopy = (code: string) => {
    copyToClipboard(code);
    setCopiedCode(code);
    setTimeout(() => setCopiedCode(null), 2000);
  };

  const handleConfirmAction = async () => {
    if (!confirmAction) return;
    setConfirmLoading(true);
    try {
      if (confirmAction.type === 'delete') {
        await api.deleteStudyPack(confirmAction.pack.packId);
      } else {
        await api.leaveStudyPack(confirmAction.pack.packId);
      }
      setPacks((prev) => prev.filter((p) => p.packId !== confirmAction.pack.packId));
      if (selectedPack?.packId === confirmAction.pack.packId) setSelectedPack(null);
      setConfirmAction(null);
    } catch {
      // Keep modal open on error — user can retry
    } finally {
      setConfirmLoading(false);
    }
  };

  const handleRefreshStreak = async () => {
    if (!selectedPack) return;
    const updated = await api.refreshPackStreak(selectedPack.packId);
    setPacks((prev) => prev.map((p) => (p.packId === updated.packId ? updated : p)));
    setSelectedPack(updated);
  };

  return (
    <Layout>
      {/* ── Page header ──────────────────────────────────────────────────── */}
      <div className="flex items-start justify-between mb-8 flex-wrap gap-4">
        <div>
          <p
            className="retro-label text-sm uppercase tracking-widest mb-1"
            style={{ color: 'var(--retro-muted)' }}
          >
            Study Pack
          </p>
          <h1
            style={{
              fontFamily: "'Kalam', cursive",
              fontWeight: 700,
              fontSize: '2rem',
              color: 'var(--retro-ink)',
              lineHeight: 1.1,
              marginBottom: 4,
            }}
          >
            Your Pack
          </h1>
          <p
            style={{
              fontFamily: "'Patrick Hand', cursive",
              fontSize: '0.95rem',
              color: 'var(--retro-ink-light)',
            }}
          >
            Study together. Every day. No excuses.
          </p>
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          <button
            onClick={() => setShowCreate(true)}
            style={stickyYellowBtn}
            className="sticky-wiggle"
          >
            <span className="material-symbols-outlined text-[16px]">add</span>
            Create Pack
          </button>
          <button onClick={() => setShowJoin(true)} style={outlineBtn}>
            <span className="material-symbols-outlined text-[16px]">group_add</span>
            Join Pack
          </button>
        </div>
      </div>

      {/* ── Error banner ─────────────────────────────────────────────────── */}
      {error && (
        <div
          role="alert"
          className="mb-6 flex items-center gap-3 px-4 py-3 rounded"
          style={{
            backgroundColor: '#fee2e2',
            border: '1px solid #fca5a5',
            color: '#991b1b',
            fontFamily: "'Patrick Hand', cursive",
          }}
        >
          <span
            className="material-symbols-outlined text-[18px]"
            style={{ fontVariationSettings: "'FILL' 1", flexShrink: 0 }}
          >
            error
          </span>
          <span>{error}</span>
          <button
            onClick={loadPacks}
            style={{
              marginLeft: 'auto',
              textDecoration: 'underline',
              background: 'none',
              border: 'none',
              color: 'inherit',
              cursor: 'pointer',
              fontFamily: "'Patrick Hand', cursive",
            }}
          >
            Retry
          </button>
        </div>
      )}

      {/* ── Main content area ─────────────────────────────────────────────── */}
      {loading ? (
        <div className={`grid gap-5 ${selectedPack ? 'lg:grid-cols-[1fr_340px]' : ''}`}>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-5">
            {[1, 2, 3].map((i) => (
              <PackCardSkeleton key={i} />
            ))}
          </div>
        </div>
      ) : packs.length === 0 && !error ? (
        <EmptyState
          onCreateClick={() => setShowCreate(true)}
          onJoinClick={() => setShowJoin(true)}
        />
      ) : packs.length > 0 ? (
        <div className={`grid gap-5 items-start ${selectedPack ? 'lg:grid-cols-[1fr_340px]' : ''}`}>
          {/* Pack cards grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-5">
            {packs.map((pack) => (
              <PackCard
                key={pack.packId}
                pack={pack}
                onSelect={() =>
                  setSelectedPack((prev) => (prev?.packId === pack.packId ? null : pack))
                }
                onDelete={() => setConfirmAction({ type: 'delete', pack })}
                onLeave={() => setConfirmAction({ type: 'leave', pack })}
                copiedCode={copiedCode}
                onCopy={handleCopy}
              />
            ))}
          </div>

          {/* Detail panel */}
          {selectedPack && (
            <PackDetailPanel
              pack={selectedPack}
              onClose={() => setSelectedPack(null)}
              onRefresh={handleRefreshStreak}
              onDelete={() => setConfirmAction({ type: 'delete', pack: selectedPack })}
              onLeave={() => setConfirmAction({ type: 'leave', pack: selectedPack })}
            />
          )}
        </div>
      ) : null}

      {/* ── Modals ──────────────────────────────────────────────────────── */}
      {showCreate && (
        <CreatePackModal onClose={() => setShowCreate(false)} onCreated={handleCreated} />
      )}
      {showJoin && <JoinPackModal onClose={() => setShowJoin(false)} onJoined={handleJoined} />}
      {confirmAction && (
        <ConfirmModal
          title={confirmAction.type === 'delete' ? 'Delete Pack?' : 'Leave Pack?'}
          message={
            confirmAction.type === 'delete'
              ? `This will permanently delete "${confirmAction.pack.name}" and remove all members. This cannot be undone.`
              : `You'll leave "${confirmAction.pack.name}". The pack's streak will continue without you.`
          }
          confirmLabel={confirmAction.type === 'delete' ? 'Delete Pack' : 'Leave Pack'}
          onConfirm={handleConfirmAction}
          onClose={() => setConfirmAction(null)}
          loading={confirmLoading}
        />
      )}
    </Layout>
  );
}
