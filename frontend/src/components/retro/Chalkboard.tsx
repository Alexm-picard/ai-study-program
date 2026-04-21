import type { CSSProperties, ReactNode } from 'react';

export interface ChalkboardProps {
  children: ReactNode;
  style?: CSSProperties;
  className?: string;
  /** Include the subtle chalk-dust texture overlay */
  withTexture?: boolean;
  as?: 'section' | 'div' | 'aside' | 'footer';
  'aria-label'?: string;
}

/**
 * Chalkboard — the dark green chalkboard / panel pattern used on the landing
 * page "How It Works" section and elsewhere.
 *
 * Content is rendered on top of the chalk-green background with an optional
 * repeating-gradient texture overlay that simulates chalk dust.
 */
export function Chalkboard({
  children,
  style,
  className = '',
  withTexture = true,
  as: Tag = 'div',
  'aria-label': ariaLabel,
}: ChalkboardProps) {
  return (
    <Tag
      aria-label={ariaLabel}
      className={className}
      style={{
        position: 'relative',
        backgroundColor: 'var(--retro-chalk-bg)',
        overflow: 'hidden',
        ...style,
      }}
    >
      {withTexture && (
        <div
          aria-hidden="true"
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage: `repeating-linear-gradient(
              0deg,
              transparent,
              transparent 3px,
              rgba(255,255,255,0.012) 3px,
              rgba(255,255,255,0.012) 4px
            )`,
            pointerEvents: 'none',
          }}
        />
      )}
      <div style={{ position: 'relative', zIndex: 1 }}>{children}</div>
    </Tag>
  );
}
