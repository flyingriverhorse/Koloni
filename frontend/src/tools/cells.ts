import type { McpRead, McpServer } from '../api/types'
import type { CellFill, CellTone } from '../shell/Cell'

/** How one of KOLONİ's own tools is let run, as its cell says it (0.1.10): without asking, or off - given to no agent. */
export type Runs = 'free' | 'off'

/** Each one's cell: green, or the empty cell. */
export const RUNS_CELL: Record<Runs, { tone: CellTone; fill: CellFill }> = {
  free: { tone: 'ok', fill: 'full' },
  off: { tone: 'plain', fill: 'none' },
}

/** Each one in words: the key's, and a cell's label where nothing more is said. */
export const RUNS_WORD: Record<Runs, string> = {
  free: 'runs without asking',
  off: 'off: given to no agent',
}

/** A `Cell`'s props for how something runs and its label. */
export const runsCell = ([runs, label]: [Runs, string]) => ({ ...RUNS_CELL[runs], label })

/** One of KOLONİ's own tools: off where it is switched off, else it runs with no card (0.2.1: what leaves the ordinary
 *  goes to Full auto's judge). */
export const builtinRuns = (on: boolean): [Runs, string] => (on ? ['free', RUNS_WORD.free] : ['off', RUNS_WORD.off])

/**
 * A reading kept by the page (`useTrust`) took this server's trust back, and it is not trusted again since - nor
 * changed: another command or other variables are watched for themselves, not for what that reading found.
 */
export const takenBack = (server: McpServer, read: McpRead | undefined) =>
  !!read &&
  !server.trusted &&
  read.new.length + read.changed.length > 0 &&
  JSON.stringify([read.server.command, read.server.env_names]) === JSON.stringify([server.command, server.env_names])

const both = (one: string[], other: string[]) => [...new Set([...one, ...other])]

/** A reading kept, with a later one merged in list by list: the later one's server, nothing named twice. */
export const mergedRead = (kept: McpRead | undefined, got: McpRead): McpRead =>
  kept
    ? {
        ...got,
        new: both(kept.new, got.new),
        changed: both(kept.changed, got.changed),
        gone: both(kept.gone, got.gone),
      }
    : got

/** What a reading found against the one before, in words; nothing that is not there is named. */
export function foundIn(read: McpRead): string {
  const parts = [
    read.new.length > 0 && `New: ${read.new.join(', ')}.`,
    read.changed.length > 0 &&
      `Changed: ${read.changed.join(', ')} - one that ran without asking is judged first again.`,
    read.gone.length > 0 && `Gone: ${read.gone.join(', ')}.`,
  ].filter(Boolean)
  return parts.length > 0 ? parts.join(' ') : 'Nothing is new, changed or gone since the reading before.'
}
