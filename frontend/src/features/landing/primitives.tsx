import React from 'react';
import { C } from '../shared/retroTokens';

export function Tape({
  rotate = 0,
  top = -10,
  left = '50%',
  width = 60,
}: {
  rotate?: number;
  top?: number;
  left?: string | number;
  width?: number;
}) {
  return (
    <div
      aria-hidden="true"
      style={{
        position: 'absolute',
        top,
        left,
        transform: `translateX(-50%) rotate(${rotate}deg)`,
        width,
        height: 18,
        backgroundColor: C.tape,
        border: '1px solid rgba(202,185,84,0.5)',
        borderRadius: 2,
        pointerEvents: 'none',
        zIndex: 10,
      }}
    />
  );
}

export function HolePunch() {
  const positions = [120, 300, 480, 660, 840, 1020, 1200];
  return (
    <div
      aria-hidden="true"
      style={{
        position: 'absolute',
        left: 18,
        top: 0,
        bottom: 0,
        width: 20,
        pointerEvents: 'none',
        zIndex: 5,
      }}
    >
      {positions.map((top) => (
        <div
          key={top}
          style={{
            position: 'absolute',
            top,
            left: 0,
            width: 18,
            height: 18,
            borderRadius: '50%',
            backgroundColor: 'rgba(210,200,188,0.8)',
            border: '1px solid rgba(180,170,158,0.6)',
            boxShadow: 'inset 0 1px 3px rgba(0,0,0,0.12)',
          }}
        />
      ))}
    </div>
  );
}

export function PaperClip({ style }: { style?: React.CSSProperties }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 60"
      width="16"
      height="40"
      style={{ color: C.paperClip, ...style }}
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
    >
      <path d="M12 4 C6 4 4 8 4 12 L4 46 C4 52 8 56 14 56 C20 56 22 52 22 46 L22 14 C22 10 20 6 14 6 C10 6 8 10 8 14 L8 44 C8 48 10 50 12 50 C14 50 16 48 16 44 L16 16" />
    </svg>
  );
}

interface StickyNoteProps {
  color?: string;
  rotate?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
  className?: string;
  hasTape?: boolean;
  tapeRotate?: number;
  onClick?: () => void;
}

export function StickyNote({
  color = C.stickyYellow,
  rotate = -2,
  children,
  style,
  className = '',
  hasTape = false,
  tapeRotate = 0,
  onClick,
}: StickyNoteProps) {
  return (
    <div
      role={onClick ? 'button' : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === 'Enter' || e.key === ' ') onClick();
            }
          : undefined
      }
      onClick={onClick}
      className={`sticky-wiggle sticky-peel ${className}`}
      style={{
        position: 'relative',
        backgroundColor: color,
        borderRadius: 2,
        padding: '16px 18px',
        boxShadow: '2px 3px 8px rgba(0,0,0,0.15), 0 1px 0 rgba(255,255,255,0.5) inset',
        transform: `rotate(${rotate}deg)`,
        ['--base-rot' as string]: `${rotate}deg`,
        cursor: onClick ? 'pointer' : 'default',
        ...style,
      }}
    >
      {hasTape && <Tape rotate={tapeRotate} top={-10} left="50%" width={54} />}
      {children}
    </div>
  );
}

export function IndexCard({
  children,
  rotate = 0,
  style,
  className = '',
}: {
  children: React.ReactNode;
  rotate?: number;
  style?: React.CSSProperties;
  className?: string;
}) {
  return (
    <div
      className={className}
      style={{
        backgroundColor: '#fffef8',
        border: '1px solid #e0d9c8',
        borderRadius: 3,
        padding: '20px 24px',
        boxShadow: '3px 4px 12px rgba(0,0,0,0.1), 0 0 0 1px rgba(0,0,0,0.04)',
        transform: `rotate(${rotate}deg)`,
        backgroundImage: `repeating-linear-gradient(to bottom, transparent, transparent 23px, rgba(147,197,253,0.35) 23px, rgba(147,197,253,0.35) 24px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
}

export function ChalkArrow({ direction = 'right' }: { direction?: 'right' | 'down' }) {
  if (direction === 'down') {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 40 60"
        width="30"
        height="45"
        fill="none"
        stroke="rgba(220,220,200,0.6)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <line x1="20" y1="4" x2="20" y2="50" strokeDasharray="6 4" />
        <polyline points="10,40 20,54 30,40" />
      </svg>
    );
  }
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 80 40"
      width="70"
      height="35"
      fill="none"
      stroke="rgba(220,220,200,0.6)"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M 4 20 C 20 8, 40 8, 56 20 C 40 30, 20 30, 4 20" strokeDasharray="6 4" fill="none" />
      <polyline points="48,10 60,20 48,30" />
    </svg>
  );
}

// Same theme-aware notebookBgStyle as features/shared/retroTokens.ts —
// see comment there. Uses CSS custom properties so dark mode flips it.
export const notebookBgStyle: React.CSSProperties = {
  backgroundColor: 'var(--retro-cream)',
  backgroundImage: [
    `repeating-linear-gradient(to bottom, transparent, transparent 31px, var(--retro-rule-line) 31px, var(--retro-rule-line) 32px)`,
    `linear-gradient(to right, transparent 51px, var(--retro-rule-margin) 51px, var(--retro-rule-margin) 53px, transparent 53px)`,
  ].join(', '),
};

export const graphBgStyle: React.CSSProperties = {
  backgroundColor: C.graphBg,
  backgroundImage: [
    `linear-gradient(${C.graphLine} 1px, transparent 1px)`,
    `linear-gradient(to right, ${C.graphLine} 1px, transparent 1px)`,
  ].join(', '),
  backgroundSize: '24px 24px',
};
