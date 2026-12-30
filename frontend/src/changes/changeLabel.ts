import type { FileChange } from '../api/types'

/**
 * A command that has the user's yes - to it, or given before (a rule, the level) - and has not
 * started: the yes is kept, and carried out when its agent has a place among the agents at work
 * and where it runs is ready. In words that stay true for both waits. It is not withdrawn - only
 * Stop ends it, with the turn.
 */
export const WAITS_FOR_A_PLACE =
  'it starts once its agent has a place among the agents at work. The approval cannot be taken back; Stop ends the work.'

/**
 * A change that never reached the project though nobody said no to it. The record does not say
 * which of the two it was, so both are said.
 */
export const NEVER_MADE =
  'Discarded — never made in the project: its working copy was thrown away, or you approved it and the work ended before it was made'

/**
 * A change an agent made on its branch, whose work was merged, put in, or sent as a pull request: as one change of all
 * of it (`_kept_closed`, app/agent/__init__.py), so there is nothing to revert here.
 */
export const TAKEN_TOGETHER = 'Merged — it went with the rest of its agent’s work, as one change: its card says where'

export const CHANGE_LABEL: Record<FileChange['status'], [text: string, tag: string]> = {
  proposed: ['Proposed', 'tag'],
  approved: ['Approved — not made yet', 'tag'],
  // Made in the agent's working copy: the project does not have it (yet).
  in_copy: ['In its copy', 'tag'],
  applied: ['Applied', 'tag tag-ok'],
  rejected: ['Rejected', 'tag'],
  // Never in the project, and nobody said no: thrown away with its working copy (Stop, or a
  // turn nobody watched), or approved and the turn ended before it was made.
  discarded: ['Discarded', 'tag'],
  reverted: ['Reverted', 'tag'],
  conflict: ['Conflict', 'tag tag-del'],
  failed: ['Not written', 'tag tag-del'],
  // Gone with its agent's branch, all of it as one change (`TAKEN_TOGETHER`).
  merged: ['Merged', 'tag'],
}
