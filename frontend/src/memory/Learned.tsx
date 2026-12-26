import { type ReactNode, useCallback, useMemo, useState } from 'react'
import { errorText } from '../api/client'
import type { MemoryRecord } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { Hive } from './hive/Hive'
import { matches } from './memoryText'
import { cellsOf, connectedOf, kindOf, MOST_LIGHTS, placesOf } from './places'
import { Reading } from './Reading'
import { useDrafts } from './useDrafts'

interface Props {
  /** The project's sentences, newest first: yours and the agents'. */
  records: MemoryRecord[]
  /** Those removed or replaced: a folder that only they are of keeps its cell. */
  past: MemoryRecord[]
  /** What is typed in the page's search; '' for nothing. */
  query: string
  /** Where else what is typed was found. */
  found: ReactNode
  /** The form for a sentence of yours, while it is open. */
  writing: ReactNode
  onCorrect: (id: string, changes: { text: string; about: string | null }) => Promise<void>
  onReject: (id: string) => Promise<void>
  onRestore: (id: string) => Promise<void>
  onConfirm: (id: string) => Promise<void>
  onOpenChat?: (id: string) => void
}

const GIVEN =
  'At the start of an answer the Orchestrator is given all you wrote and the agents’ newest, up to a hundred sentences; another agent gets those whose subject its work names; any agent can look the rest up. They are information to an agent, never your permission. One whose file changed since is given to no agent at its start until you look; an agent that looks it up still finds it, marked.'

const DONE = {
  removed: 'Removed. Agents are not given it any more.',
  confirmed: 'Still true, as you said today. Agents are given it again.',
}

/** What was just done to a sentence, with its Undo, until that is used, closed or the next one comes. */
function Done({ said, onUndo, onClose }: { said: string; onUndo: () => Promise<void>; onClose: () => void }) {
  const [error, setError] = useState<string | null>(null)
  const undo = () => onUndo().then(onClose, (err: unknown) => setError(errorText(err)))
  return (
    <div className="memory-toast">
      <span>{error ?? said}</span>
      {!error && (
        <button type="button" onClick={() => void undo()}>
          Undo
        </button>
      )}
      <button type="button" aria-label="Close" onClick={onClose}>
        ×
      </button>
    </div>
  )
}

/** The chosen sentence as it is now: itself, the one that replaced it, or the one an Undo put back; null when it is gone. */
const current = (was: MemoryRecord | null, records: MemoryRecord[]) =>
  was &&
  (records.find(record => record.id === was.id) ??
    records.find(record => record.supersedes_id === was.id) ??
    records.find(record => record.id === was.supersedes_id) ??
    null)

/** What the lights say, in words. */
function Legend({ away }: { away: boolean }) {
  const said = [
    ['learned', 'One learned sentence, the brighter the newer'],
    ['yours', 'Written by you'],
    ['look', 'Look again: its file changed'],
    ...(away ? [['away', 'Not in the project yet']] : []),
    ['tie', 'Goes with'],
  ]
  return (
    <p className="hive-legend">
      {said.map(([kind, words]) => (
        <span key={kind}>
          <i className={`bead bead-${kind}`} />
          {words}
        </span>
      ))}
      <Hint doc={GUIDE.memoryKinds}>{GIVEN}</Hint>
    </p>
  )
}

/** What the project learned: the hive, a cell for each folder and a light for each sentence, and beside it one thing to read. */
export function Learned({ records, past, query, found, writing, onOpenChat, ...ask }: Props) {
  const [open, setOpen] = useState<MemoryRecord | null>(null)
  const [placeName, setPlace] = useState<string | null>(null)
  const [lit, setLit] = useState<string | null>(null)
  const [done, setDone] = useState<{ id: string; what: keyof typeof DONE } | null>(null)
  const { drafts, ...draft } = useDrafts(records)
  // (One moment for the page: a sentence's age is in days.)
  const [now] = useState(() => Date.now())

  const chosen = current(open, records)
  if (chosen !== open) setOpen(chosen)
  // Something typed: what it finds is read, not what was read before.
  const [typed, setTyped] = useState(query)
  if (typed !== query) {
    setTyped(query)
    setOpen(null)
    setPlace(null)
  }

  const places = useMemo(() => placesOf(records, past), [records, past])
  const place = places.find(one => one.name === placeName) ?? null
  const hit = useCallback((record: MemoryRecord) => matches(record, query), [query])
  const connected = useMemo(() => connectedOf(chosen, records), [chosen, records])
  const cells = useMemo(() => {
    const near = connected.map(({ record }) => record.id)
    return cellsOf(places, { open: chosen?.id ?? null, near, place: placeName, hit, now, most: MOST_LIGHTS })
  }, [places, connected, chosen, placeName, hit, now])

  const go = useCallback(
    (id: string | null) => {
      setLit(null)
      setOpen(records.find(record => record.id === id) ?? null)
    },
    [records],
  )
  const goPlace = useCallback((name: string | null) => {
    setLit(null)
    setOpen(null)
    setPlace(name)
  }, [])
  const on = {
    onCorrect: (id: string, changes: { text: string; about: string | null }) =>
      draft.during(id, () => ask.onCorrect(id, changes)),
    onRemove: async (id: string) => {
      await draft.during(id, () => ask.onReject(id))
      setDone({ id, what: 'removed' })
    },
    onStillTrue: async (id: string) => {
      await ask.onConfirm(id)
      setDone({ id, what: 'confirmed' })
    },
    onEdit: (record: MemoryRecord) => {
      setOpen(record)
      // (A draft that is not in sight is gone on with, not closed.)
      if (record.id === chosen?.id || !drafts[record.id]) draft.toggle(record)
    },
    onDraft: draft.change,
  }
  const titles = useMemo(() => new Map(records.map(record => [record.id, record.text])), [records])

  return (
    <div className="learned">
      <div className="learned-hive">
        <Hive
          cells={cells}
          titles={titles}
          chosen={chosen?.id ?? null}
          connected={connected}
          lit={lit}
          onPick={id => go(id === chosen?.id ? null : id)}
          onPlace={name => goPlace(name === placeName && !chosen ? null : name)}
        />
        <Legend away={records.some(record => kindOf(record) === 'away')} />
      </div>
      <Reading
        all={records}
        places={places}
        records={(place?.records ?? records).filter(hit)}
        query={query}
        chosen={chosen}
        connected={connected}
        place={place}
        now={now}
        drafts={drafts}
        on={on}
        onOpen={go}
        onPlace={goPlace}
        onLit={setLit}
        onCloseDraft={draft.close}
        onOpenChat={onOpenChat}
        writing={writing}
        found={found}
      />
      <div role="status">
        {done && (
          <Done
            key={done.id + done.what}
            said={DONE[done.what]}
            onUndo={() => ask.onRestore(done.id)}
            onClose={() => setDone(null)}
          />
        )}
      </div>
    </div>
  )
}
