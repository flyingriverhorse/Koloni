import { type ReactNode, type RefObject, useEffect, useMemo, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { MemoryRecord, MemorySearch, ProjectMemory } from '../api/types'
import { Found, SearchBox } from './Find'
import { type NewFact, WriteBox } from './forms'
import { History } from './History'
import { Learned } from './Learned'
import { MemoryParts } from './MemoryParts'
import { matches, meter, type Part, partId, type Scope } from './memoryText'
import { MoreMenu } from './MoreMenu'
import { type Elsewhere, elsewhere, useDeeper } from './search'
import { YourRules } from './YourRules'

interface Props {
  /** The open project's memory; null until it has been read. */
  memory: ProjectMemory | null
  /** Why it could not be read, if it could not. */
  error?: string | null
  /** Each of these throws ApiError with the server's reason; the memory is read again after. */
  onReject: (id: string) => Promise<void>
  onRestore: (id: string) => Promise<void>
  /** Of a sentence whose source changed or moved: still true. */
  onConfirm: (id: string) => Promise<void>
  onCorrect: (id: string, changes: { text: string; about: string | null }) => Promise<void>
  onWrite: (fact: NewFact) => Promise<void>
  onSaveRules: (rules: string) => Promise<void>
  /** 0.1.10: the Project notes, a line each, yours. */
  onSaveProjectNotes: (text: string) => Promise<void>
  /** Your own preferences (22b), one text for every project; and a suggested line into them. */
  onSavePreferences: (text: string) => Promise<void>
  onAddPreference: (id: string, where: Scope) => Promise<void>
  onReload: () => Promise<void>
  /** Reads more of History. */
  onOlder: () => Promise<void>
  /** What an agent's `recall` would find for these words; left out, there is no search deeper. */
  onSearch?: (query: string) => Promise<MemorySearch>
  /** Saves what the project learned as a Markdown file; left out when there is no project. */
  onExport?: () => Promise<void>
  /** Opens the chat a sentence was learned in. */
  onOpenChat?: (id: string) => void
  /** Come from "Search in messages" (Ctrl+K), each time with a new count: the search box takes the focus, and searches the words deeper. */
  searchFor?: { words: string; n: number }
  /** 0.1.10: the page's sources (`KnowledgePage`); left out, it has no such tab. */
  sourcesPart?: ReactNode
  /** Whether the sources are the part shown; and the way to and from them. */
  sources?: boolean
  onPart?: (sources: boolean) => void
  /** How many sources may be old, on their part's tab; null while they are read. */
  old?: number | null
  /** KOLONİ's own guide added to the sources; left out where it is there already. */
  onOwnGuide?: () => Promise<void>
  /** The other projects Search deeper and Recall also look in, by name; and the way to change them. */
  linked?: string[]
  onLinked?: () => void
}

/** Newest first, whoever wrote it. */
const newest = (memory: ProjectMemory): MemoryRecord[] =>
  [...memory.core, ...memory.journal].sort(
    (a, b) => b.observed_at.localeCompare(a.observed_at) || b.created_at.localeCompare(a.created_at),
  )

/** A row to go to, once it is on the page: a search hit. */
function useGoTo() {
  const [goTo, setGoTo] = useState<{ id: string } | null>(null)
  useEffect(() => {
    const row = goTo && document.getElementById(goTo.id)
    row?.scrollIntoView?.({ block: 'center' })
    row?.focus()
  }, [goTo])
  return (id: string) => setGoTo({ id })
}

/** What is seldom needed: History, the sources read again, Export, the linked projects. */
function Seldom({
  memory,
  onHistory,
  onFailed,
  onReload,
  onExport,
  onOwnGuide,
  onLinked,
  linked = [],
}: Pick<Props, 'onReload' | 'onExport' | 'onOwnGuide' | 'onLinked' | 'linked'> & {
  memory: ProjectMemory
  onHistory: () => void
  /** Why the last of these did not work; null once one is started. */
  onFailed: (why: string | null) => void
}) {
  const start = (what: () => Promise<void>) => () => {
    onFailed(null)
    what().catch((err: unknown) => onFailed(errorText(err)))
  }
  const items = [
    {
      name: `History (${memory.past_total + memory.decisions.length})`,
      why: 'What was removed or replaced, with Take back, and the last decisions',
      act: onHistory,
    },
    {
      name: 'Look at the sources again',
      why: 'Reads again the file lines the sentences rest on',
      act: start(onReload),
    },
    onExport && {
      name: 'Export',
      why: 'What the project learned, as a Markdown file to read. A copy: editing it does not change the memory.',
      act: start(onExport),
    },
    onOwnGuide && {
      name: 'Add KOLONİ’s own guide',
      why: 'How KOLONİ works, for agents to look up when you ask about it. It is learned when you press Learn.',
      act: start(onOwnGuide),
    },
    onLinked && {
      name: 'Linked projects…',
      why: linked.length
        ? `Search deeper and Recall also look in the memory of ${linked.join(', ')}.`
        : 'Search deeper and Recall look in no other project’s memory.',
      act: onLinked,
    },
  ]
  return <MoreMenu items={items.filter(item => item !== undefined)} />
}

/** The page's head: its name, the one search, and the way to add a sentence. */
function Head({
  query,
  asked,
  adding,
  addButton,
  onQuery,
  onDeeper,
  onAdd,
}: {
  query: string
  asked: number | undefined
  adding: boolean
  addButton: RefObject<HTMLButtonElement | null>
  onQuery: (query: string) => void
  onDeeper: () => void
  onAdd: () => void
}) {
  return (
    <>
      <SearchBox query={query} asked={asked} onQuery={onQuery} onDeeper={onDeeper} />
      <button ref={addButton} type="button" className="btn memory-add" aria-expanded={adding} onClick={onAdd}>
        Add a sentence
      </button>
    </>
  )
}

const waits = (n: number) => (n ? `${n} ${n === 1 ? 'waits' : 'wait'}` : null)

/**
 * What this project remembers, in three tabs: what was learned (a hive with a cell for each folder, and beside it one
 * thing to read), your rules, and the sources to look things up in. One search on top; what is seldom needed is under
 * More. Nothing is shown as surer than its record. On a wide window the page itself never scrolls.
 */
export function MemoryPage({ memory, error, sources = false, onPart, sourcesPart, old, searchFor, ...on }: Props) {
  const [rules, setRules] = useState(false)
  const [failed, setFailed] = useState<string | null>(null)
  const [query, setQuery] = useState(searchFor?.words ?? '')
  const [adding, setAdding] = useState(false)
  // Undefined until first opened. Kept mounted after that, so a pending Take back or its error is still there.
  const [history, setHistory] = useState<boolean>()
  const addButton = useRef<HTMLButtonElement>(null)
  const goTo = useGoTo()
  const deeper = useDeeper(on.onSearch)
  const records = useMemo(() => (memory ? newest(memory) : []), [memory])

  const part: Part = sources ? 'sources' : rules ? 'rules' : 'learned'
  const show = (to: Part) => {
    if (to !== 'sources') setRules(to === 'rules')
    if ((to === 'sources') !== sources) onPart?.(to === 'sources')
  }
  // Come from Ctrl+K: its words in the box, searched deeper at once.
  const asked = useRef<number>(undefined)
  useEffect(() => {
    if (!searchFor || asked.current === searchFor.n) return
    asked.current = searchFor.n
    setQuery(searchFor.words)
    setRules(false)
    setHistory(shown => shown && false)
    deeper.ask(searchFor.words.trim())
  }, [searchFor, deeper])

  const panel = (one: Part, children: ReactNode) => (
    <div
      id={`${partId(one)}-panel`}
      role="tabpanel"
      aria-labelledby={partId(one)}
      hidden={one !== part}
      className={one === 'learned' ? 'memory-learned' : 'memory-part memory-scroll'}
    >
      {children}
    </div>
  )
  const said = error || failed
  /** The page with its memory read, or still being read. */
  const page = (head: ReactNode, seldom: ReactNode, learned: ReactNode, told: ReactNode) => (
    <div className="memory-page">
      <div className="memory-top">
        <h2>Memory</h2>
        {head}
      </div>
      <div className="memory-bar">
        <MemoryParts
          part={part}
          parts={sourcesPart ? undefined : ['learned', 'rules']}
          onPart={show}
          badges={{
            learned: memory && String(records.length),
            rules: waits(memory?.suggestions?.length ?? 0),
            sources: old ? `${old} may be old` : null,
          }}
        />
        {seldom}
      </div>
      {said && (
        <div role="alert" className="alert">
          {said}
        </div>
      )}
      {panel('learned', learned)}
      {panel('rules', told)}
      {sourcesPart && panel('sources', sourcesPart)}
    </div>
  )
  if (!memory) return page(null, null, !error && <p className="muted">Reading the project’s memory…</p>, null)

  const typed = query.trim()
  const find = (words: string) => {
    setQuery(words)
    if (!words.trim()) return
    show('learned')
    if (history) setHistory(false)
  }
  const go = (place: keyof Elsewhere, id: string) => {
    if (place === 'history') setHistory(true)
    else setRules(true)
    goTo(id)
  }
  return page(
    <Head
      query={query}
      asked={searchFor?.n}
      adding={adding}
      addButton={addButton}
      onQuery={find}
      onDeeper={() => {
        find(query)
        deeper.ask(typed)
      }}
      onAdd={() => {
        show('learned')
        if (history) setHistory(false)
        setAdding(!adding || part !== 'learned')
      }}
    />,
    <Seldom
      memory={memory}
      onHistory={() => {
        show('learned')
        setHistory(true)
      }}
      onFailed={setFailed}
      {...on}
    />,
    <>
      {history !== undefined && (
        <div hidden={!history} className="memory-scroll">
          <History memory={memory} onRestore={on.onRestore} onOlder={on.onOlder} onBack={() => setHistory(false)} />
        </div>
      )}
      <div className="memory-learned" hidden={history}>
        <Learned
          records={records}
          past={memory.past}
          query={typed}
          writing={
            adding && (
              <WriteBox
                room={meter(memory.core_chars, memory.core_limit)}
                onWrite={on.onWrite}
                onDone={() => {
                  setAdding(false)
                  addButton.current?.focus()
                }}
              />
            )
          }
          found={
            <Found
              query={typed}
              count={records.filter(record => matches(record, typed)).length}
              other={elsewhere(memory, typed)}
              deeper={deeper}
              canSearch={on.onSearch !== undefined}
              onGo={go}
            />
          }
          onCorrect={on.onCorrect}
          onReject={on.onReject}
          onRestore={on.onRestore}
          onConfirm={on.onConfirm}
          onOpenChat={on.onOpenChat}
        />
      </div>
    </>,
    <YourRules memory={memory} {...on} />,
  )
}
