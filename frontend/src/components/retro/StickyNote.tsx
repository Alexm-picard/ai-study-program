import type { CSSProperties, ReactNode, KeyboardEvent } from 'react';

export interface StickyNoteProps {
  /** Background colour — defaults to the canonical sticky yellow */
  color?: string;
  /** Rotation angle in degrees — negative tilts left, positive right */
  rotate?: number;
  children: ReactNode;
  style?: CSSProperties;
  className?: string;
  /** When true, renders a semi-transparent tape strip at the top */
  hasTape?: boolean;
  /** Rotation of the tape strip in degrees */
  tapeRotate?: number;
  onClick?: () => void;
  'aria-label'?: string;
}

/**
 * StickyNote — the yellow (or coloured) sticky-note card pattern.
 *
 * Includes a wiggle-on-hover animation via the `.sticky-wiggle` class and
 * an optional tape strip at the top. When `onClick` is provided the element
 * becomes keyboard-accessible.
 */
export function StickyNote({
  color = 'var(--retro-sticky-yellow)',
  rotate = -2,
  children,
  style,
  className = '',
  hasTape = false,
  tapeRotate = 0,
  onClick,
  'aria-label': ariaLabel,
}: StickyNoteProps) {
  const handleKeyDown = onClick
    ? (e: KeyboardEvent<HTMLDivElement>) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          onClick();
        }
      }
    : undefined;

  return (
    <div
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      aria-label={ariaLabel}
      onKeyDown={handleKeyDown}
      onClick={onClick}
      className={`sticky-wiggle sticky-peel ${className}`}
      style={{
        position: 'relative',
        backgroundColor: color,
        borderRadius: 2,
        padding: '16px 18px',
        boxShadow: 'var(--shadow-sticky)',
        transform: `rotate(${rotate}deg)`,
        ['--base-rot' as string]: `${rotate}deg`,
        cursor: onClick ? 'pointer' : 'default',
        ...style,
      }}
    >
      {hasTape && (
        <div
          aria-hidden="true"
          style={{
            position: 'absolute',
            top: -10,
            left: '50%',
            transform: `translateX(-50%) rotate(${tapeRotate}deg)`,
            width: 54,
            height: 18,
            backgroundColor: 'var(--retro-tape)',
            border: '1px solid rgba(202,185,84,0.5)',
            borderRadius: 2,
            pointerEvents: 'none',
            zIndex: 10,
          }}
        />
      )}
      {children}
    </div>
  );
}
