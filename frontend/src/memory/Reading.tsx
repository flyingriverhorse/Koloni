import { type FocusEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import type { MemoryRecord } from '../api/types'
import { ago, nameOf, rowId, sayId } from './memoryText'
import { type connectedOf, folderOf, kindOf, type Place } from './places'
import { CorrectForm, type Doing, LookAgain, Row, Sentence } from './Sentence'
import type { Draft } from './useDrafts'

/** How many sentences a list begins with, and how many of those to look at again are asked about at once. */
const MOST_ROWS = 12
const MOST_ASKED = 3

const sentences = (n: number) => `${n} ${n === 1 ? 'sentence' : 'sentences'}`

interface Props {
  places: Place[]
  /** What the list is of: those with what is typed, the newest first. */
  records: MemoryRecord[]
  query: string
  /** The one thing that is read now: a sentence, else a place, else all. */
  chosen: MemoryRecord | null
  connected: ReturnType<typeof connectedOf>
  place: Place | null
  now: number
  drafts: Record<string, Draft>
  on: Doing
  onOpen: (id: string | null) => void
  onPlace: (name: string | null) => void
  onLit: (id: string | null) => void
  onCloseDraft: (id: string) => void
  onOpenChat?: (id: string) => void
  /** The form for a sentence of yours, while it is open; and what the search found elsewhere. */
  writing: ReactNode
  found: ReactNode
}

/** The list's order: first those to look at again. */
const inOrder = (records: MemoryRecord[]) => [
  ...records.filter(record => kindOf(record) === 'look'),
  ...records.filter(record => kindOf(record) !== 'look'),
]

/** The row of a sentence; of one that is gone, the row that now stands where it stood. */
function rowAt(id: string | null, ids: string[], before: string[]) {
  if (!id) return null
  const at = before.indexOf(id)
  const next = ids.includes(id) ? [id] : [...before.slice(at + 1), ...before.slice(0, Math.max(0, at)).reverse()]
  return next.map(one => document.getElementById(sayId(one))).find(Boolean)
}

/**
 * A sentence is read from its top; a list one comes back to is as it was left. Where what had the focus went, the row
 * that was left has it, else the title. `ids`: the list's sentences; `changed`: what else may take the focus away.
 */
function useKept(spot: string, chosen: string | null, ids: string[], changed: unknown) {
  const panel = useRef<HTMLElement>(null)
  const title = useRef<HTMLHeadingElement>(null)
  const had = useRef<{ row: string | null } | null>(null)
  const was = useRef({ spot, chosen, ids })
  const lists = useRef(new Map<string, { top?: number; left?: string }>())
  const keep = (list: string, to: { top?: number; left?: string }) =>
    lists.current.set(list, { ...lists.current.get(list), ...to })
  const list = () => (chosen ? undefined : lists.current.get(spot))
  const arrive = (from: { spot: string; chosen: string | null }) => {
    if (chosen && !from.chosen) keep(from.spot, { left: chosen })
    panel.current!.scrollTop = list()?.top ?? 0
  }
  useEffect(() => {
    const from = was.current
    const moved = from.spot !== spot
    was.current = { spot, chosen, ids }
    if (moved) arrive(from)
    if (!had.current || document.activeElement !== document.body) return
    const left = moved ? (list()?.left ?? from.chosen) : had.current.row
    const row = rowAt(chosen ? null : left, ids, from.ids)
    ;(row ?? title.current)?.focus()
    // eslint-disable-next-line react-hooks/exhaustive-deps -- (`ids` and these functions are made anew each time)
  }, [spot, chosen, changed])
  const watch = {
    onFocusCapture: (event: FocusEvent) => {
      const row = event.target.closest('.sentence-rows > li')
      had.current = { row: ids.find(id => rowId(id) === row?.id) ?? null }
    },
    // (Not told when what has the focus is taken off the page. A button switched off while its work is done has not
    // been left by you.)
    onBlurCapture: ({ target }: FocusEvent) => {
      if (!target.matches(':disabled')) had.current = null
    },
    onScroll: () => {
      if (!chosen) keep(spot, { top: panel.current!.scrollTop })
    },
  }
  return { panel, title, watch }
}

/** Where one came from, a press away. */
function Back({ to, onBack }: { to: string; onBack: () => void }) {
  return (
    <button type="button" className="reading-back" onClick={onBack}>
      ‹ {to}
    </button>
  )
}

/** What the list says of itself: its name, and how much is in it. */
function headOf({ places, records, place, now }: Props): [string, string] {
  if (place) {
    const last = records[0] && ago(records[0].observed_at, now)
    return [place.name, last ? `${sentences(records.length)}, the last one ${last}` : 'Nothing is known here now.']
  }
  const total = places.filter(one => one.records.length > 0).length
  return [sentences(records.length), `in ${total} ${total === 1 ? 'place' : 'places'}`]
}

/** What the page says when there is nothing to list. */
function Nothing({ query }: { query: string }) {
  return query ? (
    <p className="muted">Search again with another word, or add the sentence yourself.</p>
  ) : (
    <p className="muted">
      When an agent finds out something the next one would need, it lights up in the hive. You can also write the first
      sentence yourself.
    </p>
  )
}

interface Listed extends Props {
  /** Whether its older ones are shown too. */
  full: boolean
  onFull: () => void
}

/** The sentences themselves. */
function Rows({ records, place, now, on, onOpen, onLit, full, onFull }: Listed) {
  const asked = Math.min(MOST_ASKED, records.filter(record => kindOf(record) === 'look').length)
  const rows = inOrder(records)
  const rest = rows.slice(asked)
  const shown = full ? rest : rest.slice(0, MOST_ROWS)
  return (
    <>
      <ul className="sentence-rows" aria-label="What the project learned">
        {rows.slice(0, asked).map(record => (
          <LookAgain key={record.id} record={record} onOpen={onOpen} onLit={onLit} on={on} />
        ))}
        {shown.map(record => (
          <Row
            key={record.id}
            record={record}
            place={place ? null : folderOf(record)}
            now={now}
            onOpen={onOpen}
            onLit={onLit}
          />
        ))}
      </ul>
      {shown.length < rest.length && (
        <button type="button" className="btn btn-small memory-older" onClick={onFull}>
          Show {rest.length - shown.length} older
        </button>
      )}
    </>
  )
}

/** The list of all, of a place, or of what was found. */
function List({ title, ...props }: Listed & { title: (words: string, className?: string) => ReactNode }) {
  const { records, query, place, onPlace } = props
  const [name, said] = headOf(props)
  const none = records.length === 0 && !place
  return (
    <>
      {place && <Back to={query ? 'Found' : 'All folders'} onBack={() => onPlace(null)} />}
      {/* (Of what was found, the search says how much, in the title's place.) */}
      {query && !place ? (
        title('Found', 'visually-hidden')
      ) : (
        <>
          {title(none ? 'Nothing learned yet' : name)}
          {!none && <p className="sentence-facts">{said}</p>}
        </>
      )}
      {none && <Nothing query={query} />}
      <Rows {...props} />
    </>
  )
}

/** The corrections being written that are not in sight: of a sentence that is gone, the words; else the way back. */
function Drafts({ drafts, chosen, records, onOpen, on, onCloseDraft }: Props & { records: MemoryRecord[] }) {
  return Object.entries(drafts).map(([id, draft]) => {
    if (draft.meanwhile === 'gone')
      return <CorrectForm key={id} draft={draft} onDraft={to => on.onDraft(id, to)} onCancel={() => onCloseDraft(id)} />
    const record = records.find(one => one.id === id)
    if (!record || id === chosen?.id) return null
    return (
      <p key={id} className="sentence-facts">
        You are correcting a sentence.{' '}
        <button type="button" className="link-btn" onClick={() => onOpen(id)}>
          Go on: {nameOf(record)}
        </button>
      </p>
    )
  })
}

/** Beside the hive: one thing at a time, read whole. All that the hive shows can be reached from here alone. */
export function Reading(props: Props & { all: MemoryRecord[] }) {
  const { chosen, connected, place, query, now, drafts, on, all, writing, found } = props
  const spot = chosen ? `sentence ${chosen.id}` : `${place ? `place ${place.name}` : 'all'} ${query}`
  const ids = inOrder(props.records).map(record => record.id)
  const { panel, title, watch } = useKept(spot, chosen?.id ?? null, ids, all)
  const [full, setFull] = useState<string[]>([])
  const heading = (words: string, className?: string) => (
    <h3 ref={title} tabIndex={-1} className={className}>
      {words}
    </h3>
  )
  const back = place?.name ?? (query ? 'Found' : 'All folders')
  return (
    <section ref={panel} className="reading" aria-label="Read" {...watch}>
      {writing}
      <Drafts {...props} records={all} />
      <div hidden={chosen !== null}>{found}</div>
      {chosen ? (
        <div key={spot} className="reading-one">
          <Back to={back} onBack={() => props.onOpen(null)} />
          <Sentence
            record={chosen}
            place={folderOf(chosen)}
            connected={connected}
            draft={drafts[chosen.id]}
            now={now}
            on={on}
            onOpen={props.onOpen}
            onPlace={() => props.onPlace(props.places.find(one => one.records.includes(chosen))?.name ?? null)}
            onLit={props.onLit}
            onOpenChat={props.onOpenChat}
            title={heading(chosen.text, 'sentence-title')}
          />
        </div>
      ) : (
        <List
          key={spot}
          {...props}
          full={full.includes(spot)}
          onFull={() => setFull([...full, spot])}
          title={heading}
        />
      )}
    </section>
  )
}
