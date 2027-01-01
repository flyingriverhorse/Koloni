import type { Merge, MergeFile } from '../api/types'
import { isKept } from './copies'

/** Why a file an agent changed in its working copy is not in the project. */
function whyNot(merge: Merge, file: MergeFile): string {
  // Whatever stood on the card: what keeps it out of the project is your no.
  if (merge.status === 'rejected') return 'you threw it away'
  if (merge.status === 'discarded' && merge.taken?.by === 'orchestrator') return 'the Orchestrator threw it away'
  if (file.note) return file.note
  return file.state === 'conflict' ? 'changed in the project meanwhile' : 'not taken'
}

/**
 * Whether a later card of the same branch merged it into the project (G85: a card discarded, its branch gone on with
 * and taken in later) - then what this card did not bring in is no longer "not in the project". A pull request is not;
 * nor a card you turned down: your Discard deleted its branch, and a later one of its name is another (`_branch_again`).
 */
export function takenInLater(merge: Merge, merges: Merge[]): boolean {
  // shortcut: a branch deleted by hand and made again under the same name would hide a true note, key on the branch's first commit if that is ever seen
  const branch = merge.branch?.name
  return (
    !!branch &&
    merge.status === 'discarded' &&
    merges.some(
      m =>
        m.branch?.name === branch &&
        m.created_at > merge.created_at &&
        m.status === 'applied' &&
        m.commit?.state !== 'pull_request',
    )
  )
}

/**
 * What of an agent's changes did not reach the project, once that is settled: a line for
 * each such file, with why. Nothing while its card still asks (a kept copy), or when
 * all of it is in - nor for a way of a Best way (`way`) the Orchestrator discarded whole: that is how
 * it came out, as its card says, and nothing is missing.
 */
export function NotApplied({ merge, name, way = false }: { merge: Merge; name: string; way?: boolean }) {
  // (`tried`: a way brought back in a later answer is an agent of no round, its card still a way's.)
  const { by, tried } = merge.taken ?? {}
  if (merge.status === 'discarded' && by === 'orchestrator' && (way || tried)) return null
  // (A file that was never offered - `left_out` - is not a change of the agent's that was not applied.)
  const settled = merge.files.filter(f => f.state !== 'applied' && f.state !== 'left_out')
  const left = isKept(merge) ? [] : settled
  if (left.length === 0) return null
  return (
    // (A card that only tells: nothing waits on it.)
    <div className="cmd-approval card-tell" role="group" aria-label={`Not all of ${name}'s work reached the project`}>
      <div className="kicker cmd-approval-kicker">Not all of {name}'s work reached the project</div>
      {left.map(f => (
        <div key={f.path} className="card-said">
          <span className="mono">{f.path}</span> — {whyNot(merge, f)}
        </div>
      ))}
    </div>
  )
}
