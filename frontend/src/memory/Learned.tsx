import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { MemoryRecord } from '../api/types'
import { Comb } from './Comb'
import { kindOf, MOST_CELLS } from './combLayout'
import { matches, sayId } from './memoryText'
import { Sentence } from './Sentence'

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
}

/** The removed sentence's Undo, until it is used, closed or the next one is removed. */
function Removed({ onUndo, onClose }: { onUndo: () => Promise<void>; onClose: () => void }) {
  const [error, setError] = useState<string | null>(null)
  const undo = () => onUndo().then(onClose, (err: unknown) => setError(errorText(err)))
  return (
    <div className="memory-toast">
      <span>{error ?? 'Removed. Agents are not given it any more.'}</span>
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
export function Learned({ records, query, found, onCorrect, onReject, onRestore, onConfirm, onOpenChat }: Props) {
  const [open, setOpen] = useState<string | null>(null)
  const [lit, setLit] = useState<string | null>(null)
  const [gone, setGone] = useState<string | null>(null)
  const [removed, setRemoved] = useState<string | null>(null)
  const [all, setAll] = useState(false)
  // (One moment for the page: a sentence's age is in days.)
  const [now] = useState(() => Date.now())
  const hit = useCallback((record: MemoryRecord) => !query || matches(record, query), [query])
  const sorted = useMemo(() => byNeed(records.filter(hit)), [records, hit])
  const most = MOST_CELLS + sorted.filter(record => kindOf(record) === 'look').length
  const shown = all ? sorted : sorted.slice(0, most)

  // The sentence whose button takes the focus once it is on the page: after a removal, a correction, a pressed cell.
  const next = useRef<((one: MemoryRecord) => boolean) | null>(null)
  const focusNext = useCallback(() => {
    const to = next.current && records.find(next.current)
    if (!to) return
    next.current = null
    const button = document.getElementById(sayId(to.id))
    button?.focus({ preventScroll: true })
    return button
  }, [records])
  useEffect(() => void focusNext(), [focusNext])

  const toggle = useCallback((id: string) => setOpen(was => (was === id ? null : id)), [])
  const pick = (id: string) => {
    toggle(id)
    if (open === id) return
    const button = document.getElementById(sayId(id))
    button?.focus({ preventScroll: true })
    button?.closest('li')?.scrollIntoView?.({ block: 'center', behavior: calm() ? 'auto' : 'smooth' })
  }
  const remove = async (id: string) => {
    const at = shown.findIndex(record => record.id === id)
    const after = (shown[at + 1] ?? shown[at - 1])?.id
    setGone(id)
    await new Promise(done => setTimeout(done, calm() ? 0 : DRAIN_MS))
    try {
      next.current = one => one.id === after
      await onReject(id)
      setRemoved(id)
    } catch (err) {
      next.current = null
      throw err
    } finally {
      setGone(null)
    }
  }
  const correct = async (id: string, changes: { text: string; about: string | null }) => {
    next.current = one => one.supersedes_id === id
    await onCorrect(id, changes)
  }

  return (
    <>
      <Comb records={records} hit={hit} open={open} lit={lit} gone={gone} now={now} onPick={pick} />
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
      <ul className="sentences" aria-label="What the project learned">
        {shown.map(record => (
          <Sentence
            key={record.id}
            record={record}
            open={open === record.id}
            now={now}
            onOpen={toggle}
            onLit={setLit}
            onCorrect={correct}
            onRemove={remove}
            onStillTrue={onConfirm}
            onOpenChat={onOpenChat}
          />
        ))}
      </ul>
      {shown.length < sorted.length && (
        <button type="button" className="btn btn-small memory-older" onClick={() => setAll(true)}>
          Show {sorted.length - shown.length} older
        </button>
      )}
      <div role="status">
        {removed && (
          <Removed
            key={removed}
            onUndo={async () => {
              next.current = one => one.id === removed
              await onRestore(removed)
            }}
            onClose={() => setRemoved(null)}
          />
        )}
      </div>
    </>
  )
}
