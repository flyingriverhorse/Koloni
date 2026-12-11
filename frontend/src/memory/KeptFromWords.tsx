import { api } from '../api/client'
import type { MemoryRecord, ProjectMemory } from '../api/types'
import { useApp } from '../state/store'
import { ownSentence, rowId, type Scope } from './memoryText'
import { RecordCard } from './RecordCard'
import { useAsk } from './useAsk'

const KEPT: Record<Scope, string> = { all: 'every project', project: 'this project' }
// A line added with no click of yours: a wish to agents, never a ground where KOLONİ decides (`preference_words.confirmed`).
const ALONE = ' · added by itself: not counted where KOLONİ decides whether a command may run'

/**
 * The lines of `where` that came from a suggestion of the Orchestrator's or the summariser's (the owner, 11 Dec 2026):
 * each with where it came from (the chat, the day), where it holds, Remove, and Move to the other place - into this
 * project's rules only your own sentence.
 */
export function KeptFromWords({ memory, where }: { memory: ProjectMemory; where: Scope }) {
  const mine = (memory.from_words ?? []).filter(record => (record.noted_by?.kept_in ?? 'all') === where)
  if (mine.length === 0) return null
  return (
    <div role="group" aria-label={`Kept from your words for ${KEPT[where]}`} className="memory-section">
      {mine.map(record => (
        <KeptLine key={record.id} record={record} where={where} />
      ))}
    </div>
  )
}

function KeptLine({ record, where }: { record: MemoryRecord; where: Scope }) {
  const { busy, error, ask } = useAsk()
  const chat = useApp(s => s.conversations.find(c => c.id === record.conversation_id)?.title)
  const to: Scope = where === 'all' ? 'project' : 'all'
  const post = (path: string, body?: unknown) =>
    void ask(async () => {
      await api.post(`/memory/${record.id}/${path}`, body)
      await useApp.getState().loadMemory()
    })
  return (
    <RecordCard
      record={record}
      error={error}
      id={rowId(record.id)}
      note={`for ${KEPT[where]} · from ${chat ? `the chat “${chat}”` : 'a chat'}${record.noted_by?.did === 'added' ? ALONE : ''}`}
      actions={
        <div className="memory-actions">
          {(to === 'all' || ownSentence(record)) && (
            <button type="button" className="btn btn-small" disabled={busy} onClick={() => post('move', { to })}>
              Move to {KEPT[to]}
            </button>
          )}
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => post('remove-line')}>
            Remove
          </button>
        </div>
      }
    />
  )
}
