import { useEffect, useMemo, useRef, useState } from 'react'
import { errorText, overWhat } from '../api/client'
import type { KnowledgeIn, KnowledgeItem } from '../api/types'
import { Comb, type CombCell } from './Comb'
import { standingOf } from './fresh'
import { CODE, isCode, kindOf } from './kind'
import { LearnBox } from './LearnBox'
import { type PanelActions, SourcePanel } from './SourcePanel'
import { type Changed, keepLimits, ownOf } from './SourceSettings'
import { cellWords } from './words'

interface Props extends PanelActions {
  /** The project's knowledge and every project's, the oldest first; null while it is read. */
  items: KnowledgeItem[] | null
  error: string | null
  /** Come to one source (its id), each time with a new count: it is chosen and comes into sight. */
  picked?: { id: string; n: number }
  /** These sources read again, being learned - and every one once one of them has ended. */
  onRead(knowledgeIds: string[]): Promise<void>
  onAdd(body: KnowledgeIn): Promise<KnowledgeItem>
  /** `overBudget`: the user's word to learn over KOLONİ's monthly budget. */
  onLearn(knowledgeId: string, overBudget?: boolean): Promise<void>
}

/** This project's code before it is scanned: a cell like any other, dashed. */
const NO_CODE: CombCell = {
  id: CODE,
  name: 'This project’s code',
  kind: 'code',
  standing: 'new',
  learned: false,
  said: 'not scanned',
  label: 'This project’s code, not scanned',
}

const cellOf = (item: KnowledgeItem): CombCell => ({
  id: item.id,
  name: item.knowledge.topic,
  kind: kindOf(item.knowledge.sources[0]),
  standing: standingOf(item.state),
  learned: !!item.state.learned,
  ...cellWords(item),
})

function CodeNotScanned({ onScan }: { onScan: () => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const [refused, setRefused] = useState<string | null>(null)
  const scan = () => {
    setBusy(true)
    setRefused(null)
    onScan()
      .catch(err => setRefused(errorText(err)))
      .finally(() => setBusy(false))
  }
  return (
    <article className="source-panel" aria-label="This project’s code">
      <h3>This project’s code</h3>
      <p className="muted">Read on this computer, no model</p>
      <p className="source-why">
        What each file defines, who calls it and which tests go with it. Agents can look it up here instead of searching
        the files. The scan is free: no model reads your code for it.
      </p>
      <div>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={scan}>
          Scan the code
        </button>
      </div>
      {refused && (
        <p role="alert" className="alert">
          {refused}
        </p>
      )}
    </article>
  )
}

const learningOf = (items: KnowledgeItem[] | null) => (items ?? []).filter(one => one.state.learning).map(one => one.id)

const ALL_EVERY = 10

/** Those that learn are read again each second, whatever a reading said, and every one each tenth time: a chat may have
 *  begun another. What ended is said, in words. */
function useLearning(items: KnowledgeItem[] | null, onRead: Props['onRead']): string {
  const learning = learningOf(items).join()
  useEffect(() => {
    if (!learning) return
    let next: ReturnType<typeof setTimeout>
    let over = false
    let times = 0
    const again = () => {
      const read = () => onRead(++times % ALL_EVERY ? learning.split(',') : [])
      if (!over) next = setTimeout(() => void read().then(again, again), 1000)
    }
    again()
    return () => {
      over = true
      clearTimeout(next)
    }
  }, [learning, onRead])
  const were = useRef<string[]>([])
  const [ended, setEnded] = useState('')
  useEffect(() => {
    const now = learningOf(items)
    const done = items?.filter(one => were.current.includes(one.id) && !now.includes(one.id)) ?? []
    were.current = now
    if (done.length || now.length) setEnded(done.map(one => cellWords(one).label).join('. '))
  }, [items])
  return ended
}

/** Memory's sources: one box to learn with, a comb with a cell for each, and beside it what the chosen one holds. */
export function KnowledgePage({ items, error, picked, onRead, onAdd, onLearn, ...actions }: Props) {
  const [chosen, setChosen] = useState<string | null>(picked?.id ?? null)
  const [seen, setSeen] = useState(picked?.n)
  // How often one was pressed or come to: each time its panel comes into sight, where the comb stands over it.
  const [come, setCome] = useState(picked ? 1 : 0)
  const choose = (id: string) => {
    setChosen(id)
    setCome(n => n + 1)
  }
  if (picked && picked.n !== seen) {
    setSeen(picked.n)
    choose(picked.id)
  }
  const two = useRef<HTMLDivElement>(null)
  const read = items !== null
  useEffect(() => {
    if (come && read) two.current?.querySelector('.source-panel')?.scrollIntoView?.({ block: 'nearest' })
  }, [come, read])
  const ended = useLearning(items, onRead)
  // Held over the month's budget, as a new turn is: the user is asked to go on.
  const [over, setOver] = useState<{ id: string; said: string } | null>(null)
  const learn = async (id: string, overBudget = false) => {
    setOver(null)
    try {
      await (overBudget ? onLearn(id, true) : onLearn(id))
    } catch (err) {
      const held = overBudget ? null : overWhat(err)
      if (!held) throw err
      setOver({ id, said: held })
    }
  }
  const learnNew = async (typed: string, changed: Changed) => {
    const own = ownOf(changed)
    // (No name: the server says what was typed is, names it, and gives back the one that is there already.)
    const { id, knowledge } = await onAdd({
      learn_with: null,
      ...own,
      topic: '',
      sources: [typed],
    })
    await keepLimits(changed)
    if (items?.some(one => one.id === id) && Object.keys(own).length > 0)
      await actions.onSave(id, { ...knowledge, ...own })
    choose(id)
    await learn(id)
  }
  // Its panel goes with it, and the focus with that: to the one shown next.
  const removed = useRef(false)
  const remove = async (id: string) => {
    removed.current = true
    try {
      await actions.onDelete(id)
    } catch (err) {
      removed.current = false
      throw err
    }
  }
  const cells = useMemo(() => {
    const code = items?.find(one => isCode(one.knowledge))
    const others = items?.filter(one => one !== code) ?? []
    return [code ? cellOf(code) : NO_CODE, ...others.map(cellOf)]
  }, [items])
  const unlearned = cells.every(cell => cell.standing === 'new')
  // Nothing chosen yet, or what was chosen is gone: the newest - the code where nothing is learned, a free first step.
  const at = cells.some(cell => cell.id === chosen) ? chosen! : cells.at(unlearned ? 0 : -1)!.id
  useEffect(() => {
    if (removed.current) two.current?.querySelector<HTMLElement>('.source-cell[aria-pressed="true"]')?.focus()
    removed.current = false
  }, [at])
  if (items === null)
    return error ? (
      <p role="alert" className="alert">
        {error}
      </p>
    ) : (
      <p className="muted">Reading the project’s sources…</p>
    )
  const item = items.find(one => one.id === at)
  return (
    <div className="knowledge-page">
      <LearnBox providers={actions.providers} onLearn={learnNew} />
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      <p role="status" className="visually-hidden">
        {ended}
      </p>
      <div ref={two} className="sources-two">
        <Comb cells={cells} chosen={at} onChoose={choose} empty={items.length === 0} />
        {item ? (
          // (Anew for each source: it starts at its top.)
          <SourcePanel
            key={item.id}
            item={item}
            onLearn={learn}
            over={over?.id === item.id ? over.said : null}
            onNotOver={() => setOver(null)}
            {...actions}
            onDelete={remove}
          />
        ) : (
          <CodeNotScanned onScan={() => learnNew(CODE, {})} />
        )}
      </div>
    </div>
  )
}
