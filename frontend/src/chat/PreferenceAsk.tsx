import { useId } from 'react'
import type { MemoryRecord } from '../api/types'
import { ScopeButtons } from '../memory/ScopeButtons'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'

/** The Orchestrator's suggestions made in this chat (suggest_preference), waiting for your word. */
const preferenceAsks = (conv: ConvState | null, suggestions: MemoryRecord[] | undefined) =>
  conv ? (suggestions ?? []).filter(one => one.origin === 'agent' && one.conversation_id === conv.conversation.id) : []

/**
 * suggest_preference (the user, 28 Nov; scope, 11 Dec 2026): a card over the message box, under the words of yours it
 * came from, for each line the Orchestrator suggested in this chat and did not add itself - a wish for this project
 * always, one for every project at Ask me first or where it names a push. This project puts it in this project's rules,
 * Every project in Your preferences, Not now leaves them as they are. The same suggestion as on the Memory page and
 * Ready for you: answered in one place, gone from all. (A line added at once has Undo in the chat: `KoloniLine`.)
 */
export function PreferenceAsk({ conv, open }: { conv: ConvState | null; open: boolean }) {
  const asks = preferenceAsks(
    open ? conv : null,
    useApp(s => s.memory?.suggestions),
  )
  if (asks.length === 0) return null
  return (
    <>
      {asks.map(one => (
        <Ask key={one.id} record={one} />
      ))}
    </>
  )
}

function Ask({ record }: { record: MemoryRecord }) {
  const id = useId()
  const s = useApp.getState()
  const heard = record.noted_by?.scope === 'project' ? 'this project' : 'every project'
  return (
    <section aria-labelledby={id} className="cmd-approval card-tell">
      <h3 id={id} className="kicker cmd-approval-kicker">
        Suggested by the Orchestrator
      </h3>
      {record.noted_by?.quote &&
        (record.checked_how ? (
          // (`preference_words.UNFOUND`: the quote is not in what you typed - never "your words")
          <p className="muted">
            {record.checked_how}: <q>{record.noted_by.quote}</q> - the Orchestrator heard a wish for {heard}:
          </p>
        ) : (
          <p className="muted">
            From your words <q>{record.noted_by.quote}</q>, the Orchestrator heard a wish for {heard}:
          </p>
        ))}
      <p>
        Keep this: <q>{record.text}</q>?
      </p>
      <ScopeButtons record={record} onAdd={s.addPreference} onReject={s.rejectMemory} />
    </section>
  )
}
