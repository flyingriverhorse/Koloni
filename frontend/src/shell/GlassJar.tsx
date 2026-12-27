import type { ReactNode } from 'react'

/** A jar's glass, from its mouth at 42 to its foot at 162. */
export const GLASS = 'M27 42Q14 48 14 64V148Q14 162 28 162H102Q116 162 116 148V64Q116 48 103 42Z'

/** The jar on the shelf of skills and on Usage's (`theme/tools.css`): `honey` stands behind its light, the rest before it. */
export function GlassJar({
  className,
  viewBox,
  honey,
  children,
}: {
  className: string
  viewBox: string
  honey: ReactNode
  children: ReactNode
}) {
  return (
    <svg className={className} viewBox={viewBox} aria-hidden="true">
      <path className="jar-glass" d={GLASS} />
      {honey}
      <path className="jar-gleam" d="M24 62V142" />
      <path className="jar-rim" d={GLASS} />
      <g className="jar-top">
        <rect className="jar-lid" x="23" y="26" width="84" height="17" rx="5" />
        <path className="jar-lid-shine" d="M28 31H102" />
      </g>
      {children}
    </svg>
  )
}
