import { titleOf } from '../agents/agentStatus'
import { AT_WORK } from '../agents/agentStatus'
import type { Agent, FileChange, Merge } from '../api/types'
import type { ConvState } from '../state/applyEvent'

/**
 * A sub-agent changes files in a working copy of the project of its own: the project gets
 * the changes once its work is over and they are taken in - asked for once per agent where you are asked (0.2.0:
 * in a chat turn you started, by the Orchestrator's take_in or your Take in). An agent
 * it opens works in the same copy. The lead, and a CLI with tools of its own, work in the
 * project itself.
 */

const nameOf = (agent: Agent) => titleOf(agent.name || agent.role_name)
/** A lead's copy is its turn's (a night's job, a branch's, Fix it's) - or, in a side of a comparison (slice 54), the side's own. */
const turnsCopy = (state: Pick<ConvState, 'runs'>, lead: Agent) =>
  !state.runs.some(r => r.id === lead.run_id && r.compare_id)
type Seen = Pick<ConvState, 'agents' | 'runs'> & Partial<Pick<ConvState, 'conversation'>>
/** Whose a lead's copy is said to be: its turn's; null: a side's own. (An old chat's recipe copy reads as its turn's.) */
const leadsCopy = (state: Seen, lead: Agent) => (turnsCopy(state, lead) ? 'the turn’s' : null)

/** The agent whose copy this agent changes files in: itself, or the one above it that has one. */
export function copyOwner(state: Pick<ConvState, 'agents'>, agent: Agent): Agent | null {
  let at: Agent | undefined = agent
  while (at?.copy?.state === 'parent') {
    const above: string | null = at.parent_agent_id
    at = state.agents.find(a => a.id === above)
  }
  return at?.copy?.state === 'own' ? at : null
}

/** What an agent's box says of where it changes files; null for one that works in the project like the lead. */
export function copyLine(state: Seen, agent: Agent): string | null {
  if (agent.copy?.state === 'too_big') return 'too big to copy — works in the project'
  if (agent.copy?.state === 'failed') return 'could not be copied — works in the project'
  if (agent.copy?.state === 'no_branch') return 'no git branch here — works in the project'
  const owner = copyOwner(state, agent)
  if (!owner) return null
  // A lead works in the project: a copy in its name is the one its turn works in.
  const whose = owner.depth === 0 ? leadsCopy(state, owner) : null
  if (whose) return owner.id === agent.id ? `holds ${whose} copy` : `works in ${whose} copy`
  if (owner.id !== agent.id) return `works in ${nameOf(owner)}'s copy`
  return owner.copy?.on_branch ? `works on branch ${owner.copy.on_branch}` : 'works in its own copy'
}

/**
 * Where a change is that was made in a working copy and is not in the project (yet):
 * "in Coder's copy". Null for every other change.
 */
export function inCopyOf(state: Seen, change: Pick<FileChange, 'status' | 'agent_id'>): string | null {
  if (change.status !== 'in_copy') return null
  const agent = state.agents.find(a => a.id === change.agent_id)
  const owner = agent && copyOwner(state, agent)
  const whose = owner?.depth === 0 ? leadsCopy(state, owner) : null
  if (whose) return `in ${whose} copy`
  return owner ? `in ${nameOf(owner)}'s copy` : 'in its copy'
}

/** The changes of an agent that wait for your decision, if any do. */
export function pendingMerge(state: Pick<ConvState, 'merges'>, agentId: string): Merge | null {
  return state.merges.find(m => m.agent_id === agentId && m.status === 'pending') ?? null
}

/**
 * Its working copy was kept on disk (its turn broke off, or it holds files that were not taken): still yours to decide -
 * take what it holds into the project, or delete the folder. Not a turn that waits for you.
 * ("kept" since B-359; "interrupted" with a folder from a server older than the page.)
 */
export const isKept = (merge: Merge) =>
  (merge.status === 'kept' || merge.status === 'interrupted') && merge.kept_in != null

/**
 * How an agent's own working copy stands, by what you have to do about it: its work is finished and waits for your Take
 * in, it was kept, or the agent is still at work in it. Null: no copy of its own, or nothing left to do with it. One answer
 * for the Workspace's Changes and for Where the work is, so the two never disagree.
 */
export function copyStands(state: Pick<ConvState, 'merges'>, agent: Agent): 'waits' | 'kept' | 'at work' | null {
  if (agent.copy?.state !== 'own') return null
  if (pendingMerge(state, agent.id)) return 'waits'
  if (state.merges.some(m => m.agent_id === agent.id && isKept(m))) return 'kept'
  return AT_WORK.has(agent.status) ? 'at work' : null
}

/**
 * B-156: a kept copy that holds a file - one that holds none is no copy to take in (its card still offers Discard).
 * shortcut: a kept copy whose folder could not be looked at shows only the files on record, maybe none; upgrade if
 * such a copy is seen left uncounted.
 */
export const keptToTake = (merge: Merge) => isKept(merge) && merge.files.length > 0

/** A merge that has a card to show: its changes wait for you, its copy was kept, or what was taken of it has a commit on record (made, a pull request, or why none). */
export const hasCard = (merge: Merge) =>
  merge.status === 'pending' || isKept(merge) || merge.commit != null || merge.taken?.by === 'orchestrator'

/** What is shown as a card for an agent (`hasCard`). */
export function cardMerges(state: Pick<ConvState, 'merges'>, agentId: string): Merge[] {
  return state.merges.filter(m => m.agent_id === agentId && hasCard(m))
}

/** Not known whose: found in the project while a CLI worked in its own copy (app/llm/told_changes.py BESIDE). It is on that
 *  agent's record, and is never counted as its work. */
export const isBeside = (change: Pick<FileChange, 'origin'>): boolean => change.origin === 'beside'
/** Whether a call is only where such a change stands on record: no tool of the agent's. */
export const isBesideCall = (changes: FileChange[], callId: string): boolean =>
  changes.some(f => f.tool_call_id === callId && isBeside(f))
/** Who made a change, for its row: `name`, its agent's, unless it is not known whose. */
export const madeBy = (change: Pick<FileChange, 'origin'>, name: string): string =>
  isBeside(change) ? 'by whom is not known' : name
/** The words for it, as under the answer (app/agent/merge.py BESIDE_LANDED). */
export const BESIDE = 'Changed in the project meanwhile, by whom is not known'

const NOT_MADE = new Set<FileChange['status']>(['proposed', 'approved', 'rejected', 'reverted', 'conflict', 'failed'])
const counted = new WeakMap<FileChange[], FileChange[]>()
/**
 * The changes, but for a file an answer made new and deleted again (a trial page): not there any more, it is no changed file
 * and nothing to open. One deleted that stood there before the answer is a change like any other.
 */
export function withoutTrials(changes: FileChange[]): FileChange[] {
  const known = counted.get(changes)
  if (known) return known
  // (Each copy has its own files; the project's are everyone's.)
  const inCopy = (f: FileChange) => f.status === 'in_copy' || f.status === 'discarded'
  const fileOf = (f: FileChange) => JSON.stringify([f.run_id, inCopy(f) ? f.agent_id : null, f.path])
  const ends = new Map<string, { made: boolean; deleted: boolean }>()
  for (const f of changes) {
    if (NOT_MADE.has(f.status)) continue
    const made = ends.get(fileOf(f))?.made ?? (f.kind === 'create' && !isBeside(f))
    ends.set(fileOf(f), { made, deleted: f.kind === 'delete' })
  }
  const left = changes.filter(f => {
    const end = ends.get(fileOf(f))
    return !(end?.made && end.deleted)
  })
  counted.set(changes, left)
  return left
}

/** The changes that are in the project, or were: what "Changes" counts. One still in a copy is not. */
export function inProject(changes: FileChange[]): FileChange[] {
  return changes.filter(c => c.status !== 'in_copy')
}

/** How many files an agent's own working copy changed so far, from its record (slice 70): the "± N files" of its node; null for one with no copy of its own, or none changed yet. */
export function copyFiles(state: Pick<ConvState, 'agents' | 'fileChanges'>, agent: Agent): number | null {
  if (agent.copy?.state !== 'own') return null
  const mine = (id: string) => {
    const by = state.agents.find(a => a.id === id)
    return !!by && copyOwner(state, by)?.id === agent.id
  }
  return (
    new Set(
      withoutTrials(state.fileChanges)
        .filter(f => f.status === 'in_copy' && mine(f.agent_id))
        .map(f => f.path),
    ).size || null
  )
}

/** 0.2.1: what the Orchestrator did with it - its way is the card's status and commit. */
export function decidedBy(merge: Pick<Merge, 'status' | 'commit'>) {
  if (merge.status === 'discarded') return 'Discarded by the Orchestrator'
  if (merge.commit?.state === 'put_in') return 'Put in by the Orchestrator, with no commit'
  return merge.commit?.state === 'pull_request'
    ? 'Sent as a pull request by the Orchestrator'
    : 'Taken in by the Orchestrator'
}
