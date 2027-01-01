import { CaretRight } from '@phosphor-icons/react'
import { Markdown } from '../chat/Markdown'
import { FoundMark } from './FoundMark'
import type { FoundRow } from './foundLooks'
import { type FoundLook, WHOSE } from './foundWords'

/** What was found on a job, a line each that opens, with what became of it: what is open, then what was left and why, and all that is
 *  mended in one line that opens. Under the answer in the chat, or at the foot of the map of its steps: there more than `most`
 *  open or left are one line too. */
export function FoundList({ rows, most = Infinity }: { rows: FoundRow[]; most?: number }) {
  if (!rows.length) return null
  const settled = (look: FoundLook) => rows.filter(row => row.look === look)
  // (`nokey`: on a canvas the Space key, which moves it, opens a fold here.)
  return (
    <section className="found found-list nodrag nokey" aria-label="What was found">
      <b>What was found</b>
      <Kind rows={rows.filter(row => !['left', 'done'].includes(row.look))} said="open" most={most} />
      <Kind rows={settled('left')} said="left, with the reason" most={most} />
      <Kind rows={settled('done')} said="mended" most={0} />
    </section>
  )
}

function Kind({ rows, said, most }: { rows: FoundRow[]; said: string; most: number }) {
  if (rows.length <= most) return rows.length > 0 && <Rows rows={rows} />
  return (
    <details className="found-fold">
      <summary>
        <FoundMark look={rows[0].look} />
        <span>
          {rows.length} {said}
        </span>
        <CaretRight size={12} className="turn-steps-caret" aria-hidden />
      </summary>
      <Rows rows={rows} />
    </details>
  )
}

const Rows = ({ rows }: { rows: FoundRow[] }) => (
  <ul>
    {rows.map(({ id, by, one, look, became }) => (
      <li key={id}>
        <FoundMark look={look} />
        <details className="found-one">
          <summary>
            <div className="found-what markdown">
              <Markdown written>{one.what}</Markdown>
            </div>
            <span className="found-end muted" title={one.became ? WHOSE : undefined}>
              {[by, one.blocking === false && 'suggestion', became].filter(Boolean).join(' · ')}
            </span>
          </summary>
        </details>
      </li>
    ))}
  </ul>
)
