import { CaretRight } from '@phosphor-icons/react'
import { Markdown } from '../chat/Markdown'
import { FoundMark } from './FoundMark'
import type { FoundRow } from './foundLooks'
import { WHOSE } from './foundWords'

/** What was found on a job, a line each with what became of it: what is open, then what was left and why, and all that is
 *  mended in one line that opens. Under the answer in the chat, or at the foot of the map of its steps. */
export function FoundList({ rows }: { rows: FoundRow[] }) {
  if (!rows.length) return null
  const mended = rows.filter(row => row.look === 'done')
  const rest = rows.filter(row => row.look !== 'done')
  return (
    <section className="found found-list nodrag" aria-label="What was found">
      <b>What was found</b>
      {rest.length > 0 && <Rows rows={rest} />}
      {mended.length > 0 && (
        <details className="found-fold">
          <summary>
            <FoundMark look="done" />
            <span>{mended.length} mended</span>
            <CaretRight size={12} className="turn-steps-caret" aria-hidden />
          </summary>
          <Rows rows={mended} />
        </details>
      )}
    </section>
  )
}

const Rows = ({ rows }: { rows: FoundRow[] }) => (
  <ul>
    {rows.map(({ id, by, one, look, became }) => (
      <li key={id}>
        <FoundMark look={look} />
        <div className="found-what markdown">
          <Markdown written>{one.what}</Markdown>
        </div>
        <span className="found-end muted" title={one.became ? WHOSE : undefined}>
          {[by, one.blocking === false && 'suggestion', became].filter(Boolean).join(' · ')}
        </span>
      </li>
    ))}
  </ul>
)
