import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { MemoryRecord } from '../api/types'
import { Comb } from './Comb'
import { kindOf, MOST_CELLS } from './combLayout'
import { matches, sayId } from './memoryText'
import { CorrectForm, Sentence } from './Sentence'
import { useDrafts } from './useDrafts'

/** How long the honey of a removed sentence takes to run out (`theme/comb.css`). */
const DRAIN_MS = 480

const calm = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

interface Props {
  /** The project's sentences, newest first: yours and the agents'. */
  records: MemoryRecord[]
  /** What is typed in the page's search; '' for nothing. */
  query: string
  /** Under the legend while something is typed: where else it was found. */
  found: ReactNode
  onCorrect: (id: string, changes: { text: string; about: string | null }) => Promise<void>
  onReject: (id: string) => Promise<void>
  onRestore: (id: string) => Promise<void>
  onConfirm: (id: string) => Promise<void>
  onOpenChat?: (id: string) => void
  /** Empties the search: a connected sentence it leaves out is opened. */
  onShowAll: () => void
}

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

/** The list's order: what needs a look first, then the newest. */
const byNeed = (records: MemoryRecord[]) => [
  ...records.filter(record => kindOf(record) === 'look'),
  ...records.filter(record => kindOf(record) !== 'look'),
]

/** What the project learned: the comb, and the same sentences as a list - a cell and its row are one thing. */
export function Learned({
  records,
  query,
  found,
  onCorrect,
  onReject,
  onRestore,
  onConfirm,
  onOpenChat,
  onShowAll,
}: Props) {
  const [open, setOpen] = useState<string | null>(null)
  const [lit, setLit] = useState<string | null>(null)
  const [gone, setGone] = useState<string | null>(null)
  const [done, setDone] = useState<{ id: string; what: keyof typeof DONE } | null>(null)
  const { drafts, ...draft } = useDrafts(records)
  const [all, setAll] = useState(false)
  // (One moment for the page: a sentence's age is in days.)
  const [now] = useState(() => Date.now())
  const hit = useCallback((record: MemoryRecord) => !query || matches(record, query), [query])
  const sorted = useMemo(() => byNeed(records.filter(hit)), [records, hit])
  const most = MOST_CELLS + sorted.filter(record => kindOf(record) === 'look').length
  const shown = all ? sorted : sorted.slice(0, most)

  // The open one's connected sentences stay lit in the comb, the rest dims - but not while something is typed: then the
  // search says what is lit.
  const connected = useMemo(() => {
    const near = records.find(record => record.id === open)?.connected ?? []
    return near.flatMap(({ id }) => records.find(record => record.id === id) ?? [])
  }, [records, open])
  const near = useCallback(
    (record: MemoryRecord) => connected.length === 0 || record.id === open || connected.includes(record),
    [connected, open],
  )

  // The sentence that takes the focus once its row is on the page: of a pressed cell, after a removal, a correction.
  const next = useRef<{ is: (one: MemoryRecord) => boolean; block: 'center' | 'nearest' } | null>(null)
  useEffect(() => {
    const wanted = next.current
    const to = wanted && records.find(wanted.is)
    const button = to && document.getElementById(sayId(to.id))
    if (!button) return
    next.current = null
    button.focus({ preventScroll: true })
    button.closest('li')?.scrollIntoView?.({ block: wanted.block, behavior: calm() ? 'auto' : 'smooth' })
  })

  const toggle = useCallback((id: string) => setOpen(was => (was === id ? null : id)), [])
  const go = useCallback((id: string) => {
    next.current = { is: one => one.id === id, block: 'center' }
    setOpen(id)
  }, [])
  const pick = (id: string) => (open === id ? setOpen(null) : go(id))
  /** To a connected one, which the search or the list's end may leave out. */
  const goConnected = (id: string) => {
    if (!shown.some(record => record.id === id)) {
      setAll(true)
      onShowAll()
    }
    go(id)
  }
  const remove = async (id: string) => {
    const at = shown.findIndex(record => record.id === id)
    const after = (shown[at + 1] ?? shown[at - 1])?.id
    setGone(id)
    await new Promise(done => setTimeout(done, calm() ? 0 : DRAIN_MS))
    try {
      await draft.during(id, () => onReject(id))
      next.current = { is: one => one.id === after, block: 'nearest' }
      setDone({ id, what: 'removed' })
    } finally {
      setGone(null)
    }
  }
  const correct = async (id: string, changes: { text: string; about: string | null }) => {
    next.current = { is: one => one.supersedes_id === id, block: 'nearest' }
    await draft.during(id, () => onCorrect(id, changes))
  }
  const stillTrue = async (id: string) => {
    next.current = { is: one => one.supersedes_id === id, block: 'nearest' }
    await onConfirm(id)
    setDone({ id, what: 'confirmed' })
  }

  return (
    <>
      <Comb
        records={records}
        hit={hit}
        near={query ? hit : near}
        open={open}
        lit={lit}
        gone={gone}
        now={now}
        onPick={pick}
      />
      {found}
      {records.length === 0 && (
        <div className="memory-empty">
          <b>The comb is empty</b>
          <p className="muted">
            When an agent finds out something the next one would need, it fills a cell here. You can also write the
            first sentence yourself.
          </p>
        </div>
      )}
      {records.length > 0 && shown.length === 0 && (
        <div className="memory-empty">
          <b>Nothing learned about “{query}”</b>
          <p className="muted">Search again with another word, or add the sentence yourself.</p>
        </div>
      )}
      {Object.entries(drafts).map(
        ([id, one]) =>
          one.meanwhile === 'gone' && (
            <CorrectForm key={id} draft={one} onDraft={to => draft.change(id, to)} onCancel={() => draft.close(id)} />
          ),
      )}
      <ul className="sentences" aria-label="What the project learned">
        {shown.map(record => (
          <Sentence
            key={record.id}
            record={record}
            open={open === record.id}
            connected={open === record.id ? connected : undefined}
            now={now}
            onOpen={toggle}
            onLit={setLit}
            onCorrect={correct}
            onRemove={remove}
            onStillTrue={stillTrue}
            draft={drafts[record.id]}
            onEdit={() => draft.toggle(record)}
            onDraft={to => draft.change(record.id, to)}
            onOpenChat={onOpenChat}
            onGo={goConnected}
          />
        ))}
      </ul>
      {shown.length < sorted.length && (
        <button type="button" className="btn btn-small memory-older" onClick={() => setAll(true)}>
          Show {sorted.length - shown.length} older
        </button>
      )}
      <div role="status">
        {done && (
          <Done
            key={done.id + done.what}
            said={DONE[done.what]}
            onUndo={async () => {
              await onRestore(done.id)
              next.current = { is: one => one.id === done.id, block: 'nearest' }
            }}
            onClose={() => setDone(null)}
          />
        )}
      </div>
    </>
  )
}
