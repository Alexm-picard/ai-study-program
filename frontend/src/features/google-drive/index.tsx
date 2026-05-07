import { useState } from 'react';
import type React from 'react';
import type { DriveFile } from '../../types';

// ── Retro style objects ────────────────────────────────────────────────────────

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

// ── Helpers ───────────────────────────────────────────────────────────────────

const FILE_META: Record<string, { icon: string; bg: string; text: string; label: string }> = {
  pdf: { icon: 'picture_as_pdf', bg: 'bg-error-container', text: 'text-error', label: 'PDF' },
  docx: {
    icon: 'description',
    bg: 'bg-primary-container',
    text: 'text-on-primary-container',
    label: 'DOCX',
  },
  doc: {
    icon: 'description',
    bg: 'bg-primary-container',
    text: 'text-on-primary-container',
    label: 'DOC',
  },
  png: {
    icon: 'image',
    bg: 'bg-tertiary-container',
    text: 'text-on-tertiary-container',
    label: 'PNG',
  },
  jpg: {
    icon: 'image',
    bg: 'bg-tertiary-container',
    text: 'text-on-tertiary-container',
    label: 'JPG',
  },
  jpeg: {
    icon: 'image',
    bg: 'bg-tertiary-container',
    text: 'text-on-tertiary-container',
    label: 'JPG',
  },
  mp3: {
    icon: 'audio_file',
    bg: 'bg-secondary-container',
    text: 'text-on-secondary-container',
    label: 'MP3',
  },
  wav: {
    icon: 'audio_file',
    bg: 'bg-secondary-container',
    text: 'text-on-secondary-container',
    label: 'WAV',
  },
  txt: {
    icon: 'article',
    bg: 'bg-surface-container',
    text: 'text-on-surface-variant',
    label: 'TXT',
  },
};

export function getFileMeta(name: string, mimeType: string) {
  // Non-null assertions are safe: the keys below are all literal keys
  // defined in FILE_META above. noUncheckedIndexedAccess infers the record
  // access as possibly-undefined even when the key is a known literal.
  const ext = name.includes('.') ? (name.split('.').pop() ?? '').toLowerCase() : '';
  const hit = FILE_META[ext];
  if (hit) return { ...hit };
  if (mimeType.includes('pdf')) return FILE_META['pdf']!;
  if (mimeType.includes('image')) return FILE_META['png']!;
  if (mimeType.includes('audio')) return FILE_META['mp3']!;
  if (mimeType.includes('document') || mimeType.includes('word')) return FILE_META['docx']!;
  if (mimeType.includes('text')) return FILE_META['txt']!;
  if (mimeType.includes('google-apps.document')) return { ...FILE_META['docx']!, label: 'Doc' };
  if (mimeType.includes('google-apps.presentation'))
    return { ...FILE_META['pdf']!, label: 'Slides' };
  if (mimeType.includes('google-apps.spreadsheet')) return { ...FILE_META['txt']!, label: 'Sheet' };
  return {
    icon: 'attach_file',
    bg: 'bg-surface-container',
    text: 'text-on-surface-variant',
    label: ext.toUpperCase() || 'FILE',
  };
}

export function formatBytes(bytes: number): string {
  if (bytes === 0) return '—';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return Math.round((bytes / Math.pow(k, i)) * 10) / 10 + ' ' + sizes[i];
}

export type SortKey = 'name' | 'size' | 'date';

export const SORT_OPTIONS: { key: SortKey; icon: string; label: string }[] = [
  { key: 'name', icon: 'sort_by_alpha', label: 'Name' },
  { key: 'size', icon: 'data_usage', label: 'Size' },
  { key: 'date', icon: 'schedule', label: 'Recent' },
];

// ── Thumbnail area ─────────────────────────────────────────────────────────────

export function ThumbnailArea({
  file,
  meta,
  imported,
}: {
  file: DriveFile;
  meta: { icon: string; bg: string; text: string; label: string };
  imported: boolean;
}) {
  const [imgFailed, setImgFailed] = useState(false);
  const showIcon = !file.thumbnailLink || imgFailed;

  return (
    <div
      className={`${showIcon ? meta.bg : 'bg-surface-container'} flex items-center justify-center h-32 flex-shrink-0 relative overflow-hidden`}
    >
      {file.thumbnailLink && !imgFailed && (
        <img
          src={file.thumbnailLink.replace(/=s\d+$/, '=s400')}
          alt={file.name}
          className="w-full h-full object-cover"
          onError={() => setImgFailed(true)}
        />
      )}
      {showIcon && (
        <span
          className={`material-symbols-outlined text-5xl ${meta.text}`}
          style={{ fontVariationSettings: "'FILL' 1" }}
        >
          {meta.icon}
        </span>
      )}

      <span
        className={`absolute bottom-2 left-2 text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded ${meta.bg} ${meta.text}`}
      >
        {meta.label}
      </span>

      {imported && (
        <span className="absolute top-2 right-2 chip-success text-[10px] font-bold uppercase tracking-tight px-2 py-0.5 rounded-full flex items-center gap-1">
          <span className="material-symbols-outlined text-[11px]">check_circle</span>
          Imported
        </span>
      )}
    </div>
  );
}

// ── Drive file card ────────────────────────────────────────────────────────────

export function DriveCard({
  file,
  importing,
  imported,
  onImport,
}: {
  file: DriveFile;
  importing: boolean;
  imported: boolean;
  onImport: (id: string, name: string) => void;
}) {
  const meta = getFileMeta(file.name, file.mimeType);

  return (
    <div
      className="group relative overflow-hidden flex flex-col transition-all duration-200 hover:shadow-md sticky-wiggle"
      style={graphCardStyle}
    >
      <ThumbnailArea file={file} meta={meta} imported={imported} />

      <div className="p-3.5 flex flex-col gap-1.5 flex-1">
        <p
          className="text-sm font-semibold text-on-surface truncate leading-snug"
          title={file.name}
        >
          {file.name}
        </p>
        <div className="flex items-center justify-between mt-auto pt-1">
          <span className="text-xs text-on-surface-variant">{formatBytes(file.size)}</span>
          <span className="text-xs text-on-surface-variant">
            {new Date(file.modifiedTime).toLocaleDateString('en-US', {
              month: 'short',
              day: 'numeric',
            })}
          </span>
        </div>
      </div>

      {!imported && (
        <div className="absolute inset-0 bg-surface/60 backdrop-blur-[2px] rounded-2xl flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
          <button
            onClick={() => onImport(file.fileId, file.name)}
            disabled={importing}
            className="btn btn-primary btn-sm shadow-lg"
          >
            {importing ? (
              <>
                <span className="material-symbols-outlined text-[14px] animate-spin">
                  progress_activity
                </span>
                Importing…
              </>
            ) : (
              <>
                <span className="material-symbols-outlined text-[14px]">download</span>
                Import
              </>
            )}
          </button>
        </div>
      )}
    </div>
  );
}
