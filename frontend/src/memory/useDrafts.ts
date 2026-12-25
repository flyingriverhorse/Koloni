import { useState } from 'react'
import type { MemoryRecord } from '../api/types'

/** A correction being written: your words, kept here and not in the row, which a search may hide or a newer sentence take over. */
export interface Draft {
  text: string
  about: string
  /** Its sentence was replaced as you wrote ("newer": the row it stands in has the new one), or is no longer in effect. */
  meanwhile?: 'newer' | 'gone'
  /** Your own save or removal is on its way: that its row goes is no news. */
  held?: boolean
}

type Drafts = Record<string, Draft>

/** The drafts beside the sentences as they are now: one whose sentence was replaced goes to the new one. */
function follow(drafts: Drafts, records: MemoryRecord[]): Drafts {
  const moved = Object.entries(drafts).map(([id, draft]): [string, Draft] => {
    if (draft.held || records.some(record => record.id === id)) return [id, draft]
    const newer = records.find(record => record.supersedes_id === id && !drafts[record.id])
    return newer ? [newer.id, { ...draft, meanwhile: 'newer' }] : [id, { ...draft, meanwhile: 'gone' }]
  })
  return Object.fromEntries(moved)
}

export function useDrafts(records: MemoryRecord[]) {
  const [drafts, setDrafts] = useState<Drafts>({})
  const [seen, setSeen] = useState(records)
  if (seen !== records) {
    setSeen(records)
    setDrafts(follow(drafts, records))
  }
  const change = (id: string, to: Partial<Draft>) =>
    setDrafts(was => (was[id] ? { ...was, [id]: { ...was[id], ...to } } : was))
  const close = (id: string) => setDrafts(({ [id]: _closed, ...rest }) => rest)
  return {
    drafts,
    change,
    close,
    toggle: (record: MemoryRecord) =>
      drafts[record.id]
        ? close(record.id)
        : setDrafts({ ...drafts, [record.id]: { text: record.text, about: record.about ?? '' } }),
    /** Does something that takes the sentence out of the list: done, its draft goes; refused, it stays. */
    async during(id: string, act: () => Promise<void>) {
      change(id, { held: true })
      try {
        await act()
        close(id)
      } catch (err) {
        change(id, { held: false })
        throw err
      }
    },
  }
}
