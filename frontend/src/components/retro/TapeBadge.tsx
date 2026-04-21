import type { CSSProperties } from 'react';

export interface TapeBadgeProps {
  /** Rotation angle in degrees */
  rotate?: number;
  /** Vertical offset from the top edge of the parent */
  top?: number;
  /** Horizontal position — accepts any CSS value (e.g. '50%', 0, '30px') */
  left?: string | number;
  /** Width in pixels */
  width?: number;
  style?: CSSProperties;
}

/**
 * TapeBadge — the semi-transparent scotch-tape strip that pins sticky notes
 * and index cards to surfaces.
 *
 * Position the parent element as `position: relative` and this component will
 * use `position: absolute` to overlay itself. Pass `aria-hidden` implicitly
 * via the component (it is always decorative).
 */
export function TapeBadge({
  rotate = 0,
  top = -10,
  left = '50%',
  width = 60,
  style,
}: TapeBadgeProps) {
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
        backgroundColor: 'var(--retro-tape)',
        border: '1px solid rgba(202,185,84,0.5)',
        borderRadius: 2,
        pointerEvents: 'none',
        zIndex: 10,
        ...style,
      }}
    />
  );
}
