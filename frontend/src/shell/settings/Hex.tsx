import type { Icon } from '@phosphor-icons/react'
import { hexPath } from './hexPath'

/** A cell with a small sign in it: the words beside it say what it says. */
export function Hex({ icon: Sign }: { icon: Icon }) {
  return (
    <span className="st-hex" aria-hidden="true">
      <svg viewBox="0 0 66 76">
        <path className="st-wall" strokeLinejoin="round" d={hexPath(66, 76)} />
      </svg>
      <Sign size={26} />
    </span>
  )
}
