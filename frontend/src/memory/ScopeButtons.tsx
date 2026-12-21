import type { MemoryRecord } from '../api/types'
import { byClick, heardFrom, type Scope } from './memoryText'
import { useAsk } from './useAsk'

const LABEL: Record<Scope, string> = { project: 'This project', all: 'Every project' }

/**
 * A suggestion's answers (the owner, 11 Dec 2026): This project (into this project's rules), Every project (into Your
 * preferences), Not now. The Orchestrator's scope only orders them - its pick first; This project only for your own
 * sentence or the Orchestrator's line for this project, shown whole (`byClick`): a project's rule can let a command
 * run, so it is never written but on your click.
 */
export function ScopeButtons({
  record,
  onAdd,
  onReject,
}: {
  record: MemoryRecord
  onAdd: (id: string, where: Scope) => Promise<void>
  onReject: (id: string) => Promise<void>
}) {
  const { busy, error, ask } = useAsk()
  const offered: Scope[] = !byClick(record)
    ? ['all']
    : record.noted_by?.scope === 'project'
      ? ['project', 'all']
      : ['all', 'project']
  const heard = heardFrom(record.noted_by?.not_own)
  return (
    <>
      {/* (one click keeps it - Every project confirms it: what it was heard from is said here) */}
      {heard && (
        <p role="note" className="muted">
          {`This line was ${heard}: not a sentence you typed alone.`}
        </p>
      )}
      <div className="decided-btns">
        {offered.map((where, n) => (
          <button
            key={where}
            type="button"
            className={n === 0 ? 'btn btn-small btn-primary' : 'btn btn-small'}
            disabled={busy}
            onClick={() => void ask(() => onAdd(record.id, where))}
          >
            {LABEL[where]}
          </button>
        ))}
        <button
          type="button"
          className="btn btn-small"
          disabled={busy}
          onClick={() => void ask(() => onReject(record.id))}
        >
          Not now
        </button>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </>
  )
}
