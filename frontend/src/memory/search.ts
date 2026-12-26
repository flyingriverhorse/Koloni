import { useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { MemorySearch, ProjectMemory } from '../api/types'
import { boxRules, decisionId, decisionOf, hasWords, linesOf, matches, rowId } from './memoryText'

/** What is on this page beside the list: the row or the box each hit stands on. */
export interface Elsewhere {
  rules: string[]
  history: string[]
}

/** The folder's rules, shown where they differ from the saved ones. */
export const FOLDER_RULES = 'memory-folder-rules'

/** Where every word typed stands on the page, outside the learned sentences. */
export function elsewhere(memory: ProjectMemory, query: string): Elsewhere {
  const rows = (records: ProjectMemory['core']) =>
    records.filter(record => matches(record, query)).map(record => rowId(record.id))
  const lines = (text: string | null | undefined, id: string) =>
    linesOf(text)
      .filter(line => hasWords(line, query))
      .map(() => id)
  return {
    rules: [
      ...lines(memory.preferences, 'memory-preferences'),
      ...lines(boxRules(memory), 'memory-rules'),
      // (The folder's own text, where it says other, stands under the box.)
      ...(memory.rules_differ ? lines(memory.rules, FOLDER_RULES) : []),
      ...rows(memory.suggestions ?? []),
      ...rows((memory.from_words ?? []).filter(record => record.status === 'active')),
      ...lines(memory.project_notes, 'memory-notes'),
    ],
    history: [
      ...rows(memory.past),
      ...memory.decisions
        .filter(decision => hasWords(`${decisionOf(decision)} ${decision.text ?? ''}`, query))
        .map(decisionId),
    ],
  }
}

export interface Deeper {
  found: { query: string; result: MemorySearch } | null
  busy: boolean
  error: string | null
  ask: (query: string) => void
}

/** The search an agent's `recall` makes, for the words given; only the latest one's answer is shown. */
export function useDeeper(onSearch?: (query: string) => Promise<MemorySearch>): Deeper {
  const [found, setFound] = useState<Deeper['found']>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const searches = useRef(0)
  const ask = async (query: string) => {
    if (!query || !onSearch) return
    const mine = ++searches.current
    const latest = () => mine === searches.current
    setBusy(true)
    setError(null)
    try {
      const result = await onSearch(query)
      if (latest()) setFound({ query, result })
    } catch (err) {
      if (latest()) setError(errorText(err))
    } finally {
      if (latest()) setBusy(false)
    }
  }
  return { found, busy, error, ask: query => void ask(query) }
}
