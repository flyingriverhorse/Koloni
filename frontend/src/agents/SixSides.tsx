import { type CSSProperties, useId, useState } from 'react'
import type { Role } from '../api/types'
import { Hex, RoleFace } from './RoleFace'
import { type Here, names, SIDES, sideMoves, sideOf, sideSays, withTools } from './sides'

/** The big cell: its six sides, each with its name beside it. A side pressed gives the role that whole group of tools or
 *  takes it away; the line under it names each tool the click moves. */
export function SixSides({
  role,
  here,
  now = false,
  onTools,
}: {
  role: Pick<Role, 'name' | 'builtin' | 'knows' | 'tools'>
  here: Here
  /** An agent of it is at work. */
  now?: boolean
  onTools: (tools: string[], words: string) => void
}) {
  const id = useId()
  const [near, setNear] = useState<number | null>(null)
  const sides = SIDES.map((_, at) => sideOf(at, role.tools, here))
  const moves = sides.map(sideMoves)
  const next = moves.map(({ on, tools }) => withTools(role.tools, tools, on))
  /** The tools the click moves; or why it moves none: the server keeps a role with at least one tool. */
  const says = (at: number) =>
    next[at].length === 0
      ? 'A role needs at least one tool: turn another on first'
      : `Turns ${moves[at].on ? 'on' : 'off'}: ${names(moves[at].tools)}`
  const press = (at: number) => {
    const { on, tools } = moves[at]
    if (next[at].length === 0 || tools.length === 0) return
    onTools(next[at], `${sides[at].label}: ${on ? 'on' : 'off'} (${names(tools)})`)
  }
  return (
    <>
      <div className={`ag-six${now ? ' ag-six-now' : ''}`}>
        <Hex
          className="ag-big"
          w={128}
          h={142}
          slope={34}
          rim={8}
          gap={20}
          lit={sides.map(side => side.lit)}
          onSide={press}
        />
        <span className="ag-six-face">
          <RoleFace role={role} size={42} />
        </span>
        {sides.map((side, at) => {
          const all = side.has.length === side.all.length
          return (
            <button
              key={side.label}
              type="button"
              className="ag-six-side"
              data-at={at}
              style={{ '--row': [1, 1, 2, 3, 3, 2][at] } as CSSProperties}
              aria-pressed={side.has.length === 0 ? false : all ? true : 'mixed'}
              aria-disabled={next[at].length === 0 || undefined}
              aria-describedby={`${id}-${at}`}
              title={says(at)}
              onPointerEnter={() => setNear(at)}
              onPointerLeave={() => setNear(null)}
              onFocus={() => setNear(at)}
              onBlur={() => setNear(null)}
              onClick={() => press(at)}
            >
              <b>{side.label}</b>
              <small>{sideSays(side)}</small>
              <span id={`${id}-${at}`} hidden>
                {says(at)}
              </span>
            </button>
          )
        })}
      </div>
      <p className="muted ag-six-says" aria-hidden="true">
        {near === null ? 'Press a side to give or take those tools.' : `${says(near)}.`}
      </p>
    </>
  )
}
