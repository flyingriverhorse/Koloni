import { type FormEvent, useEffect, useRef } from 'react'
import type { MemorySearch } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { saidWhere } from './memoryText'
import { RecordCard } from './RecordCard'
import type { Deeper, Elsewhere } from './search'

/** What a record of a linked project says of itself (22c): the server's words for an agent, in short. */
const NOT_CHECKED_HERE = 'its files are not in this project: it could not be checked here'

/** The page's one search. `asked`: how often it was come to from Ctrl+K; each time the box takes the focus. */
export function SearchBox({
  query,
  asked,
  onQuery,
  onDeeper,
}: {
  query: string
  asked: number | undefined
  onQuery: (query: string) => void
  onDeeper: () => void
}) {
  const box = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (asked !== undefined) box.current?.focus()
  }, [asked])
  return (
    <form
      role="search"
      className="memory-search"
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        onDeeper()
      }}
    >
      <input
        ref={box}
        type="search"
        className="input"
        aria-label="Search what KOLONİ knows here"
        placeholder="Search what KOLONİ knows here"
        maxLength={300}
        value={query}
        onChange={e => onQuery(e.target.value)}
      />
    </form>
  )
}

/**
 * In the title's place while something is typed: how many sentences have it, where else on the page it stands, and the search
 * deeper - the memory, the project's earlier messages and the linked projects, as an agent's `recall` looks.
 */
export function Found({
  query,
  count,
  other,
  deeper,
  canSearch,
  onGo,
}: {
  query: string
  /** How many learned sentences have the words. */
  count: number
  other: Elsewhere
  deeper: Deeper
  canSearch: boolean
  onGo: (place: keyof Elsewhere, id: string) => void
}) {
  const place = (where: keyof Elsewhere, words: string) =>
    other[where].length > 0 && (
      <button type="button" className="link-btn" onClick={() => onGo(where, other[where][0])}>
        {other[where].length} in {words}
      </button>
    )
  // An emptied box clears what was found deeper too.
  const found = query ? deeper.found : null
  return (
    <section className={query ? undefined : 'memory-found-none'} aria-label="Search">
      <div className="memory-found-line">
        {/* (On the page from the start, so the first count is announced too.) */}
        <span role="status">{query && `${count} ${count === 1 ? 'sentence has' : 'sentences have'} “${query}”`}</span>
        {query && (
          <>
            {place('rules', 'Your rules')}
            {place('history', 'History')}
            {canSearch && (
              <button type="button" className="link-btn" disabled={deeper.busy} onClick={() => deeper.ask(query)}>
                Search deeper
              </button>
            )}
            {canSearch && (
              <Hint doc={GUIDE.memorySearch}>
                Search deeper (Enter) is the same search an agent’s recall makes: it looks in the memory, in what was
                said in this project’s earlier messages - yours, the Orchestrator’s answers and agents’ reports, never
                what a tool returned - and in the linked projects.
              </Hint>
            )}
          </>
        )}
      </div>
      {query && deeper.error && (
        <div role="alert" className="alert">
          {deeper.error}
        </div>
      )}
      <div aria-live="polite">{found && deeperFound(found)}</div>
    </section>
  )
}

/** What a search deeper found, as an agent's `recall` would: in the memory, in earlier messages, and in the linked projects. */
function deeperFound(found: { query: string; result: MemorySearch }) {
  const own = found.result.memory.filter(record => !record.from_project)
  const linked = found.result.memory.filter(record => record.from_project)
  const saidHere = found.result.turns.filter(said => !said.project)
  const saidLinked = found.result.turns.filter(said => said.project)
  return (
    <>
      <h4 className="memory-found-head">Searched deeper for “{found.query}”</h4>
      {own.length === 0 ? (
        <p className="muted">Nothing on record speaks to “{found.query}”.</p>
      ) : (
        <ul className="memory-list" aria-label="What an agent would find in the memory">
          {own.map(record => (
            <li key={record.id}>
              <RecordCard record={record} />
            </li>
          ))}
        </ul>
      )}
      <h4 className="memory-found-head">In earlier messages</h4>
      {saidHere.length === 0 ? (
        <p className="muted">Nothing said in earlier messages speaks to “{found.query}”.</p>
      ) : (
        <ul className="memory-list" aria-label="In earlier messages">
          {saidHere.map(said => (
            <Said key={`${said.run_id}:${said.who}:${said.at}`} said={said} />
          ))}
        </ul>
      )}
      {(linked.length > 0 || saidLinked.length > 0) && (
        <>
          <h4 className="memory-found-head">In linked projects</h4>
          <ul className="memory-list" aria-label="In linked projects">
            {linked.map(record => (
              <li key={record.id}>
                <div className="memory-meta">
                  <span className="tag">from project {record.from_project}</span>
                  <span className="muted">{NOT_CHECKED_HERE}</span>
                </div>
                <RecordCard record={record} />
              </li>
            ))}
            {saidLinked.map(said => (
              <Said key={`${said.run_id}:${said.who}:${said.at}`} said={said} />
            ))}
          </ul>
        </>
      )}
    </>
  )
}

function Said({ said }: { said: MemorySearch['turns'][number] }) {
  return (
    <li className="memory-record">
      <div className="memory-said-text">“{said.excerpt}”</div>
      <div className="memory-meta muted">
        {saidWhere(said)}
        {said.project && <span className="tag">from project {said.project}</span>}
      </div>
    </li>
  )
}
