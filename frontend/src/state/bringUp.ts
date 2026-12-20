import type { Agent, FileChange, Run } from '../api/types'
import { TERMINAL, type ConvState } from './applyEvent'

// The changes a run stopped to ask about that were brought up in the Workspace (`toBringUp`).
const broughtUp = new Set<string>()

/**
 * The change to bring up in the Workspace on this event, once each: as its run comes to wait on it
 * (`run.updated`), or as it comes while its run waits already (the two events may come in either order) - or,
 * its run over (a background agent that outlived its answer: an over run says nothing of a wait), as its agent
 * comes to wait on it (`agent.updated`). Never again for it on a later event of the same wait: closed by you, it
 * stays closed (on CI the window came back after the user's ✕ and took the Escape meant for another popover).
 */
export function toBringUp(conv: ConvState, type: string, payload: unknown): FileChange | undefined {
  const change =
    type === 'run.updated' && (payload as Run).status === 'waiting_approval'
      ? conv.fileChanges.findLast(f => f.run_id === (payload as Run).id && f.status === 'proposed')
      : type === 'file_change.created'
        ? asked(conv, payload as FileChange)
        : type === 'agent.updated' && (payload as Agent).status === 'waiting'
          ? outlived(conv, payload as Agent)
          : undefined
  if (!change || broughtUp.has(change.id)) return undefined
  broughtUp.add(change.id)
  return change
}

/** A change that comes proposed while its run waits already: the one to bring up. */
const asked = (conv: ConvState, change: FileChange) =>
  change.status === 'proposed' && conv.runs.some(r => r.id === change.run_id && r.status === 'waiting_approval')
    ? change
    : undefined

/**
 * The change an agent of a run that is over waits on (its last proposed one). Not on the change itself: one
 * written directly - in its copy, say - comes proposed too, and is applied at once with no wait.
 */
const outlived = (conv: ConvState, agent: Agent) =>
  conv.fileChanges.findLast(
    f =>
      f.agent_id === agent.id &&
      f.status === 'proposed' &&
      conv.runs.some(r => r.id === f.run_id && TERMINAL.has(r.status)),
  )

/** Forget what was brought up (tests only). */
export function forgetBroughtUp(): void {
  broughtUp.clear()
}
