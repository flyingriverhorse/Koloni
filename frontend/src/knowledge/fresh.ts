import type { KnowledgeState } from '../api/types'

export type Standing = 'learning' | 'failed' | 'new' | 'changed' | 'learned'

/**
 * How a source stands. `learned` says only that no change is known (memory/knowledge.py `stale`), never that it is
 * fresh: a repository, a folder, a site or the code scan is not looked at again between learnings.
 */
export function standingOf(state: KnowledgeState): Standing {
  if (state.learning) return 'learning'
  if (state.failed) return 'failed'
  if (!state.learned) return 'new'
  return state.stale ? 'changed' : 'learned'
}

/** A source whose guide may be old: counted on the sources' tab. */
export const mayBeOld = (state: KnowledgeState) => standingOf(state) === 'changed'
