import type { BacklogTask } from '../api/types'
import type { CellFill, CellTone } from '../shell/Cell'

/** How a task stands, as its cell says it. */
export type Stands = 'done' | 'running' | 'yours' | 'stuck' | 'queued' | 'proposed'

/** Each state's cell: done green, at work honey, your word a honey rim lightly filled, blocked red-orange, to do empty,
 *  proposed a thin rim. */
export const CELL: Record<Stands, { tone: CellTone; fill: CellFill }> = {
  done: { tone: 'ok', fill: 'full' },
  running: { tone: 'honey', fill: 'full' },
  yours: { tone: 'honey', fill: 'soft' },
  stuck: { tone: 'warn', fill: 'full' },
  queued: { tone: 'plain', fill: 'none' },
  proposed: { tone: 'plain', fill: 'thin' },
}

/**
 * A To-do task, with its word on its row: done; waiting for you (on a card in its chat, at "done?", its work to take
 * in); doing (a label the Orchestrator sets); stuck; else queued or to do.
 */
export function taskStands(task: BacklogTask): [Stands, string] {
  if (task.status === 'done') return ['done', 'done']
  if (task.status === 'review') return ['yours', task.not_in ? 'waits for Take in' : 'done?']
  if (task.status === 'doing') return task.waiting ? ['yours', 'waits for you'] : ['running', 'doing']
  if (task.status === 'blocked') return ['stuck', 'blocked']
  if (task.status === 'proposed') return ['proposed', 'proposed']
  return ['queued', 'to do']
}
