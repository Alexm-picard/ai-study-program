import type { CSSProperties, ReactNode } from 'react';

export interface RuledPaperProps {
  children: ReactNode;
  style?: CSSProperties;
  className?: string;
  /** Include the left red-margin line */
  withMargin?: boolean;
  /** Include the three-hole punch strip on the left */
  withHoles?: boolean;
  as?: 'section' | 'div' | 'article' | 'main';
  'aria-label'?: string;
}

const HOLE_POSITIONS = [120, 300, 480, 660, 840, 1020, 1200];

/**
 * RuledPaper — the lined notebook-paper card pattern used for content areas.
 *
 * Renders horizontal blue rule lines every 32px plus an optional red margin
 * line at 52px from the left. Optionally includes the three-hole-punch
 * decorative strip.
 */
export function RuledPaper({
  children,
  style,
  className = '',
  withMargin = false,
  withHoles = false,
  as: Tag = 'div',
  'aria-label': ariaLabel,
}: RuledPaperProps) {
  const backgroundLayers: string[] = [
    // Horizontal rule lines every 32px
    `repeating-linear-gradient(
      to bottom,
      transparent,
      transparent 31px,
      var(--retro-rule-line) 31px,
      var(--retro-rule-line) 32px
    )`,
  ];

  if (withMargin) {
    backgroundLayers.push(
      `linear-gradient(
        to right,
        transparent 51px,
        var(--retro-rule-margin) 51px,
        var(--retro-rule-margin) 53px,
        transparent 53px
      )`,
    );
  }

  return (
    <Tag
      aria-label={ariaLabel}
      className={className}
      style={{
        position: 'relative',
        backgroundColor: 'var(--retro-cream)',
        backgroundImage: backgroundLayers.join(', '),
        ...style,
      }}
    >
      {withHoles && (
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
          {HOLE_POSITIONS.map((top) => (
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
      )}
      {children}
    </Tag>
  );
}
