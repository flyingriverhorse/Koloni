import { type CSSProperties, useState } from 'react'
import type { McpServer } from '../api/types'
import { Bee, FlowerHead } from './Flower'
import { kindOf, titleOfServer } from './ready'
import type { Look } from './standing'

/** How high each flower stands, in turn. */
const HEIGHTS = [150, 122, 140, 112, 146, 126, 136, 118]
/** More than this, and they stand smaller, in rows. */
const FEW = 6

export interface Plant {
  server: McpServer
  look: Look
  /** Its state in words, under its name. */
  words: string
  /** An agent has a call of it open. */
  used: boolean
}

/** The meadow: each connected server a flower, a button that opens its panel. */
export function Meadow({
  plants,
  open,
  fresh,
  onOpen,
}: {
  plants: Plant[]
  open: string | null
  /** Added a moment ago: it grows. */
  fresh: string | null
  onOpen: (id: string) => void
}) {
  // (Grown once: not again each time the tab is shown.)
  const [grown, setGrown] = useState<string | null>(null)
  return (
    <div className={`meadow${plants.length > FEW ? ' meadow-many' : ''}`}>
      <svg className="meadow-land" viewBox="0 0 1000 250" preserveAspectRatio="none" aria-hidden="true">
        <path className="meadow-hill" d="M0 178C200 130 420 196 620 168S900 140 1000 172V250H0Z" />
        <path className="meadow-ground" d="M0 208C300 178 550 214 750 196S950 190 1000 202V250H0Z" />
      </svg>
      {plants.length === 0 ? (
        <div className="meadow-none">
          <b>Nothing planted yet</b>
          <span>Pick one below. It grows here, and you say which agents may use it.</span>
        </div>
      ) : (
        <ul className="meadow-beds" aria-label="Servers">
          {plants.map(({ server, look, words, used }, at) => {
            const high = HEIGHTS[at % HEIGHTS.length]
            const bend = at % 2 ? 14 : -14
            return (
              <li key={server.id}>
                <button
                  id={`tools-row-${server.id}`}
                  type="button"
                  className={`plant plant-${look}`}
                  aria-expanded={open === server.id}
                  aria-controls={open === server.id ? `tools-server-${server.id}` : undefined}
                  onClick={() => onOpen(server.id)}
                >
                  <svg className="plant-drawn" viewBox="0 0 150 190" aria-hidden="true">
                    <g
                      className={fresh === server.id && grown !== fresh ? 'plant-grows' : undefined}
                      onAnimationEnd={() => setGrown(server.id)}
                    >
                      <path
                        className="plant-stem"
                        d={`M75 190C${75 + bend} ${190 - high * 0.35} ${75 - bend} ${190 - high * 0.7} 75 ${190 - high}`}
                      />
                      <path
                        className="plant-leaf"
                        d={`M${75 + bend * 0.3} ${190 - high * 0.32}q${bend * 2.4} -24 ${bend * 3.2} -2q${-bend * 1.4} 12 ${-bend * 3.2} 2Z`}
                      />
                      <g transform={`translate(75 ${190 - high})${look === 'bad' ? ' rotate(38)' : ''}`}>
                        <FlowerHead kind={kindOf(server)} look={look} />
                      </g>
                    </g>
                  </svg>
                  {used && (
                    <span className="plant-bee" style={{ '--head': `${190 - high}px` } as CSSProperties}>
                      <Bee />
                    </span>
                  )}
                  <span className="plant-label">
                    <span className="plant-name">{titleOfServer(server)}</span> <small>{words}</small>
                  </span>
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
