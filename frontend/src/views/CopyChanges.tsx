import { DiffView } from '../changes/DiffView'
import { SIDE_BY_SIDE } from '../changes/split'
import { useWorkingCopy } from '../changes/WorkingCopy'
import { useApp } from '../state/store'
import { useWidth } from './TwoPane'
import { keyOf } from './views'

// All the copy changed in the file: its card's diff, or before one its working copy's. A finished try may have lost
// its folder; its last recorded diff still belongs to that try.
export function CopyFile({ agentId, path, stamp }: { agentId: string; path: string; stamp: string }) {
  const state = useApp(s => s.conv)
  const body = useWidth()
  const same = (file: { path: string }) => keyOf(file.path) === keyOf(path)
  const file = state?.merges
    .filter(card => card.agent_id === agentId)
    .flatMap(card => card.files)
    .findLast(same)
  const copy = useWorkingCopy(file ? null : agentId, stamp)
  const change = state?.fileChanges.findLast(one => one.agent_id === agentId && same(one))
  if (copy === undefined) return null
  const diff = (file ?? copy?.files.find(same) ?? change)?.diff
  return (
    <div ref={body.measure} className="changes-body">
      <section aria-label={path} className="copy-file" data-ask={path}>
        <p className="mono view-where">{path}</p>
        {diff != null ? (
          <DiffView diff={diff} path={path} split={(body.width ?? 0) >= SIDE_BY_SIDE} />
        ) : (
          <p className="muted">No diff on record.</p>
        )}
      </section>
    </div>
  )
}

/** The way to a copy's card from Changes, by the group it is in: the card takes it in or throws it away. */
const TO_ITS_CARD: Record<string, string> = { 'Waits for you': 'Take in…', Kept: 'Look' }

/** An agent's working copy as its work goes on (slice 70): each file it changed so far, from what it was, with its diff. */
export function CopyChanges({ agentId, stamp, group }: { agentId: string; stamp: string; group?: string }) {
  const copy = useWorkingCopy(agentId, stamp)
  const body = useWidth()
  if (copy === undefined) return null
  if (copy === null)
    return <p className="view-empty muted">Its working copy is not there any more: its work is over.</p>
  if (copy.files.length === 0) return <p className="view-empty muted">Nothing changed in its working copy yet.</p>
  const card = group && TO_ITS_CARD[group]
  return (
    <div ref={body.measure} className="changes-body">
      {card && (
        <p className="view-where">
          <button
            type="button"
            className={`btn btn-small${group === 'Kept' ? '' : ' btn-primary'}`}
            title="Its card, in the agent's window: Take in or Discard there"
            onClick={() => useApp.getState().select(`agent:${agentId}`)}
          >
            {card}
          </button>
        </p>
      )}
      {copy.files.map(file => (
        <section key={file.path} aria-label={file.path} className="copy-file" data-ask={file.path}>
          <p className="mono view-where">
            {file.path} <span style={{ color: 'var(--ok)' }}>+{file.additions}</span>{' '}
            <span style={{ color: 'var(--del)' }}>−{file.deletions}</span>
          </p>
          <DiffView diff={file.diff} path={file.path} split={(body.width ?? 0) >= SIDE_BY_SIDE} />
        </section>
      ))}
    </div>
  )
}
