import type { CSSProperties } from 'react'
import type { Kind } from './ready'
import type { Look } from './standing'

/** A petal, from the middle up: narrower where there are more. */
const petal = (petals: number) => {
  const w = petals > 7 ? 8 : petals > 5 ? 11 : 14
  return `M0 0C${-w} -12 ${-w} -34 0 -40C${w} -34 ${w} -12 0 0Z`
}

/** A flower's head, its middle at 0,0: how it stands is its shape (theme/tools.css), its words are beside it. */
export function FlowerHead({ kind, look }: { kind: Kind; look: Look }) {
  return (
    <g className={`flower flower-${look}`} style={{ '--petal': `var(--petal-${kind.colour})` } as CSSProperties}>
      {Array.from({ length: kind.petals }, (_, at) => (
        <path
          key={at}
          className="petal"
          style={{ '--turn': `${(360 / kind.petals) * at}deg` } as CSSProperties}
          d={petal(kind.petals)}
        />
      ))}
      <circle r={look === 'open' || look === 'changed' ? 11 : 6} />
    </g>
  )
}

/** A bee: flying to a flower while an agent has a call open, sitting on a jar for a role that read the skill. */
export function Bee() {
  return (
    <svg className="bee" width="26" height="20" viewBox="0 0 26 20" aria-hidden="true">
      <g className="bee-wing">
        <ellipse cx="10" cy="5" rx="4" ry="6" opacity=".55" />
        <ellipse cx="16" cy="5" rx="4" ry="6" opacity=".4" />
      </g>
      <ellipse className="bee-body" cx="13" cy="12" rx="10" ry="6.5" />
      <path className="bee-stripes" d="M10 5.9v12.2M15 5.7v12.6" />
    </svg>
  )
}
