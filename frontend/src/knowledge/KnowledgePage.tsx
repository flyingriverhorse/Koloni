import { useEffect, useMemo, useRef, useState } from 'react'
import { errorText, overWhat } from '../api/client'
import type { KnowledgeIn, KnowledgeItem } from '../api/types'
import { Comb, type CombCell } from './Comb'
import { standingOf } from './fresh'
import { CODE, isCode, kindOf, topicOf } from './kind'
import { LearnBox } from './LearnBox'
import { type PanelActions, SourcePanel } from './SourcePanel'
import { type Changed, keepLimits } from './SourceSettings'
import { cellWords } from './words'

interface Props extends PanelActions {
  /** The project's knowledge and every project's, the oldest first; null while it is read. */
  items: KnowledgeItem[] | null
  error: string | null
  /** Come to one source (its id), each time with a new count: it is chosen and comes into sight. */
  picked?: { id: string; n: number }
  onReload(): Promise<void>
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
        What each file defines, who calls it and which tests go with it. Agents look here before they search the files.
        Free: no model reads it.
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

/** Memory's sources: one box to learn with, a comb with a cell for each, and beside it what the chosen one holds. */
export function KnowledgePage({ items, error, picked, onReload, onAdd, onLearn, ...actions }: Props) {
  const [chosen, setChosen] = useState<string | null>(picked?.id ?? null)
  const [seen, setSeen] = useState(picked?.n)
  if (picked && picked.n !== seen) {
    setSeen(picked.n)
    setChosen(picked.id)
  }
  const learning = items?.some(one => one.state.learning) ?? false
  // While one learns: read again each second, until it is done.
  useEffect(() => {
    if (!learning) return
    const again = setTimeout(() => void onReload(), 1000)
    return () => clearTimeout(again)
  }, [learning, items, onReload])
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
  // Added, and its learning refused: the same words pressed again learn that one, not a second.
  const added = useRef<{ source: string; id: string } | null>(null)
  const learnNew = async (source: string, changed: Changed) => {
    const all = items ?? []
    const there =
      all.find(one => one.knowledge.sources.length === 1 && one.knowledge.sources[0] === source) ??
      all.find(one => one.id === added.current?.id && added.current.source === source)
    const own = await keepLimits(changed)
    if (there && Object.keys(own).length > 0) await actions.onSave(there.id, { ...there.knowledge, ...own })
    const id = (there ?? (await onAdd({ learn_with: null, ...own, topic: topicOf(source, all), sources: [source] }))).id
    added.current = { source, id }
    setChosen(id)
    await learn(id)
  }
  const cells = useMemo(() => {
    const code = items?.find(one => isCode(one.knowledge))
    const others = items?.filter(one => one !== code) ?? []
    return [code ? cellOf(code) : NO_CODE, ...others.map(cellOf)]
  }, [items])
  if (items === null)
    return error ? (
      <p role="alert" className="alert">
        {error}
      </p>
    ) : (
      <p className="muted">Reading the project’s sources…</p>
    )
  const empty = cells.every(cell => cell.standing === 'new')
  // Nothing chosen yet, or what was chosen is gone: the newest - the code where nothing is learned, a free first step.
  const at = cells.some(cell => cell.id === chosen) ? chosen! : cells.at(empty ? 0 : -1)!.id
  const item = items.find(one => one.id === at)
  return (
    <div className="knowledge-page">
      <LearnBox providers={actions.providers} onLearn={learnNew} />
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      <div className="sources-two">
        <Comb cells={cells} chosen={at} onChoose={setChosen} empty={empty} />
        {item ? (
          // (Anew for each source: it starts at its top.)
          <SourcePanel
            key={item.id}
            item={item}
            onLearn={learn}
            over={over?.id === item.id ? over.said : null}
            onNotOver={() => setOver(null)}
            {...actions}
          />
        ) : (
          <CodeNotScanned onScan={() => learnNew(CODE, {})} />
        )}
      </div>
    </div>
  )
}
