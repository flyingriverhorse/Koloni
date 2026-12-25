import { api } from '../api/client'
import type { MemoryRecord, ProjectMemory } from '../api/types'
import { useApp } from '../state/store'
import { byClick, heardFrom, rowId, type Scope } from './memoryText'
import { RecordCard } from './RecordCard'
import { useAsk } from './useAsk'

const KEPT: Record<Scope, string> = { all: 'every project', project: 'this project' }
// A line added with no click of yours: a wish to agents, never a ground where KOLONİ decides (`preference_words.confirmed`).
const ALONE = 'added by itself: not counted where KOLONİ decides whether a command may run'

/**
 * The lines of `where` that came from a suggestion of the Orchestrator's or the summariser's (the owner, 11 Dec 2026):
 * each with where it came from (the chat, the day), where it holds, Remove, and Move to the other place - into this
 * project's rules only your own sentence. A line of your preferences added by itself says so, with Keep as mine - also
 * one whose suggestion is not on this page (said in another project, or one deleted).
 */
export function KeptFromWords({ memory, where }: { memory: ProjectMemory; where: Scope }) {
  const mine = (memory.from_words ?? []).filter(record => (record.noted_by?.kept_in ?? 'all') === where)
  const marked = memory.unconfirmed ?? []
  const alone = where === 'all' ? marked.filter(line => !mine.some(record => record.text === line)) : []
  if (mine.length === 0 && alone.length === 0) return null
  return (
    <div role="group" aria-label={`Kept from your words for ${KEPT[where]}`} className="memory-section">
      {mine.map(record => (
        <KeptLine key={record.id} record={record} where={where} unconfirmed={marked.includes(record.text)} />
      ))}
      {alone.map(line => (
        <AloneLine key={line} line={line} heard={heardFrom(memory.unconfirmed_heard?.[line])} />
      ))}
    </div>
  )
}

/** Keep as mine: the line counts where KOLONİ decides from now on - only from this page. */
function KeepAsMine({ line, busy, ask }: { line: string } & Pick<ReturnType<typeof useAsk>, 'busy' | 'ask'>) {
  return (
    <button
      type="button"
      className="btn btn-small"
      disabled={busy}
      onClick={() =>
        void ask(async () => {
          await api.post('/preferences/keep-as-mine', { line })
          await useApp.getState().loadMemory()
        })
      }
    >
      Keep as mine
    </button>
  )
}

function KeptLine({ record, where, unconfirmed }: { record: MemoryRecord; where: Scope; unconfirmed: boolean }) {
  const { busy, error, ask } = useAsk()
  const chat = useApp(s => s.conversations.find(c => c.id === record.conversation_id)?.title)
  const to: Scope = where === 'all' ? 'project' : 'all'
  // Kept for this project by itself (`preference_words.by_itself`): beside its rules until Keep as mine puts it there.
  const beside = record.status === 'active'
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
      note={[
        `for ${KEPT[where]}`,
        `from ${chat ? `the chat “${chat}”` : 'a chat'}`,
        // (words you showed, a piece of a sentence, words you pasted: `preference_words.not_own`)
        heardFrom(record.noted_by?.not_own),
        (unconfirmed || beside) && ALONE,
      ]
        .filter(Boolean)
        .join(' · ')}
      actions={
        <div className="memory-actions">
          {beside
            ? byClick(record) && (
                <button
                  type="button"
                  className="btn btn-small"
                  disabled={busy}
                  title="Puts it into this project’s rules, as yours"
                  onClick={() => post('move', { to: 'project' })}
                >
                  Keep as mine
                </button>
              )
            : unconfirmed && <KeepAsMine line={record.text} busy={busy} ask={ask} />}
          {(to === 'all' || byClick(record)) && (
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

/** A line of your preferences added by itself whose suggestion is not on this page: the note and Keep as mine. */
function AloneLine({ line, heard }: { line: string; heard: string | null }) {
  const { busy, error, ask } = useAsk()
  return (
    <article className="memory-record">
      <div className="memory-meta mono muted">{['for every project', heard, ALONE].filter(Boolean).join(' · ')}</div>
      <div className="memory-row-line">
        <div className="memory-row-body">
          <div className="memory-text">{line}</div>
        </div>
        <div className="memory-actions">
          <KeepAsMine line={line} busy={busy} ask={ask} />
        </div>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </article>
  )
}
