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

/** Each state in words: the legend's, and a cell's label where nothing more is said. */
export const STANDS_WORD: Record<Stands, string> = {
  done: 'done',
  running: 'at work',
  yours: 'waits for your word',
  stuck: 'blocked',
  queued: 'to do',
  proposed: 'proposed',
}

/**
 * A To-do task, with its word on its row: done; waiting for you (on a card in its chat, at "done?", its work to take
 * in, its push); doing (a label the Orchestrator sets); stuck; else queued or to do. `push`: the night parked a push of it for you.
 */
export function taskStands(task: BacklogTask, push = false): [Stands, string] {
  if (task.status === 'done') return ['done', 'done']
  if (push) return ['yours', 'push waits for you']
  if (task.status === 'review') return ['yours', task.not_in ? 'waits for Take in' : 'done?']
  if (task.status === 'doing') return task.waiting ? ['yours', 'waits for you'] : ['running', 'doing']
  if (task.status === 'blocked') return ['stuck', 'blocked']
  if (task.status === 'proposed') return ['proposed', 'proposed']
  return ['queued', 'to do']
}
