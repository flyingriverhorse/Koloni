import type { MemoryRecord, ProjectMemory } from '../api/types'
import { decisionId, decisionOf, leftHow, moment, rowId } from './memoryText'
import { RecordCard } from './RecordCard'
import { useAsk } from './useAsk'

/** A record that is no longer in effect: still on record, and it can be taken back. */
function PastRecord({ record, onRestore }: { record: MemoryRecord; onRestore: (id: string) => Promise<void> }) {
  const { busy, error, ask } = useAsk()
  return (
    <RecordCard
      record={record}
      error={error}
      id={rowId(record.id)}
      note={leftHow(record)}
      actions={
        <button
          type="button"
          className="btn btn-small"
          disabled={busy}
          onClick={() => void ask(() => onRestore(record.id))}
        >
          Take back
        </button>
      }
    />
  )
}

/** The last decisions, and what was removed or replaced: in the place of the comb while it is looked at. */
export function History({
  memory,
  onRestore,
  onOlder,
  onBack,
}: {
  memory: ProjectMemory
  onRestore: (id: string) => Promise<void>
  /** Reads more of what was removed or replaced. */
  onOlder: () => Promise<void>
  onBack: () => void
}) {
  const { busy, ask } = useAsk()
  const older = memory.past_total - memory.past.length
  return (
    <section className="memory-section" aria-label="History">
      <div className="memory-head">
        <h3>History</h3>
        <button type="button" className="btn btn-small" autoFocus onClick={onBack}>
          Back to the comb
        </button>
      </div>
      <p className="muted memory-hint">
        Nothing is deleted. KOLONİ knows that each decision came from this page, not who made it: if one was not yours,
        look into it.
      </p>
      <section className="memory-section" aria-label="Removed or replaced">
        <h4>Removed or replaced</h4>
        {memory.past.length === 0 && <p className="muted">Nothing has been removed or replaced.</p>}
        {memory.past.map(record => (
          <PastRecord key={record.id} record={record} onRestore={onRestore} />
        ))}
        {older > 0 && (
          <button
            type="button"
            className="btn btn-small memory-older"
            disabled={busy}
            onClick={() => void ask(onOlder)}
          >
            Show older ({older} more)
          </button>
        )}
      </section>
      <section className="memory-section" aria-label="Recent decisions">
        <h4>Recent decisions</h4>
        {memory.decisions.length === 0 ? (
          <p className="muted">Nothing has been decided yet.</p>
        ) : (
          <ul className="memory-list">
            {memory.decisions.map(decision => (
              <li key={decisionId(decision)} id={decisionId(decision)} tabIndex={-1} className="memory-decision">
                {[decisionOf(decision), decision.text].filter(Boolean).join(' · ')}
                <span className="muted"> · {moment(decision.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  )
}
