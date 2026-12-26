import { type KeyboardEvent, useState } from 'react'
import type { Project, Provider, Usage } from '../api/types'
import { modelName } from '../shell/modelName'
import { money } from './cost'
import {
  type By,
  costWords,
  type ModelRow,
  mostFirst,
  restOnPlans,
  started,
  STARTERS,
  tokensShortly,
  valueOf,
} from './usageText'
import { type Row, UsageTable } from './UsageTable'
import { type Open, same, type View } from './view'

/** A row of the list and of its table: what it opens, its name, what stands beside the name, and its cost in words. */
export interface Spent extends Omit<Row, 'name' | 'key'> {
  view: View
  sub: string
  costText: string
  mono?: boolean
  /** Of a model: false where all of it failed and said nothing. */
  answered?: boolean
}

export const modelSpent = (row: ModelRow, providers: Provider[]): Spent => {
  const provider = row.provider_name ?? 'unknown provider'
  return {
    view: { of: 'model', id: `${provider}/${row.model_id}`, provider: row.provider_id, model: row.model_id },
    text: modelName(row.model_id),
    sub: provider,
    mono: true,
    answered: row.answered,
    numbers: row,
    cost: row.cost,
    costText: costWords(row, providers),
    unpriced: Boolean(row.cost?.cache_unpriced),
  }
}

type Tab = 'chats' | 'models' | 'who'
const TABS: [Tab, name: string, table: string, first: string][] = [
  ['chats', 'Chats', 'Usage by conversation', 'Chat'],
  ['models', 'Models', 'Usage by provider and model', 'Model'],
  ['who', 'Who started it', 'Usage by who sent the message', 'Started by'],
]
const FIRST = 5

/** The rows of each tab, the most first. A chat's or a starter's cost is its models' added up: with none, it ran on a plan
 *  where all that has no cost here did. */
export function spentOf(
  usage: Usage,
  { by, providers, nameOf }: { by: By; providers: Provider[]; nameOf: (projectId: string | null) => string },
): Record<Tab, Spent[]> {
  const none = restOnPlans(usage.by_model, providers) ? 'plan' : '–'
  const costOf = (row: { cost?: ModelRow['cost'] }) => (row.cost ? money(row.cost) : none)
  return {
    chats: mostFirst(usage.by_conversation, by).map(row => ({
      view: { of: 'chat', id: row.conversation_id, name: row.title, where: nameOf(row.project_id) },
      text: row.title,
      sub: nameOf(row.project_id),
      numbers: row,
      cost: row.cost,
      costText: costOf(row),
    })),
    models: mostFirst(usage.by_model, by).map(row => modelSpent(row, providers)),
    who: mostFirst(usage.by_start, by).map(row => ({
      view: { of: 'who', id: row.started_by },
      text: STARTERS[row.started_by],
      sub: started(row).replace(/ by KOLONİ itself$/, ''),
      numbers: row,
      cost: row.cost,
      costText: costOf(row),
      requests: row.started_by === 'koloni',
    })),
  }
}

/** The list's rows as bars: each a button to its reading, its share of the largest beside its numbers. */
function Bars({ rows, by, here, view, onOpen }: { rows: Spent[]; by: By; here: boolean; view: View; onOpen: Open }) {
  const values = rows.map(row => valueOf({ ...row.numbers, cost: row.cost }, by) ?? 0)
  const most = Math.max(0, ...values)
  return (
    <ul className="usage-rows">
      {rows.map((row, nth) => (
        <li key={row.view.id}>
          <button
            type="button"
            className="usage-row"
            aria-pressed={same(view, row.view)}
            onClick={event => onOpen(row.view, event.currentTarget)}
          >
            <span className="usage-row-name" title={row.text}>
              <span className={row.mono ? 'mono' : undefined}>{row.text}</span>
              {!(here && row.view.of === 'chat') && (
                <>
                  {' '}
                  <small>{row.sub}</small>
                </>
              )}
            </span>{' '}
            <span className="usage-share" aria-hidden="true">
              {values[nth] > 0 && <i style={{ width: `${(values[nth] / most) * 100}%` }} />}
            </span>
            <span className="usage-row-tokens">
              {tokensShortly(row.numbers)} <span className="visually-hidden">tokens</span>
            </span>{' '}
            <span className="usage-row-cost">{row.costText.split(' · ')[0]}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

function Tabs({ tab, onTab }: { tab: Tab; onTab: (tab: Tab) => void }) {
  const at = TABS.findIndex(([id]) => id === tab)
  // The arrow keys, Home and End move along the tabs (one tab stop, chosen as it is reached).
  function onTabKey(event: KeyboardEvent<HTMLDivElement>) {
    const to = ({ ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: TABS.length - 1 } as Record<string, number>)[
      event.key
    ]
    if (to === undefined) return
    event.preventDefault()
    const next = TABS[(to + TABS.length) % TABS.length][0]
    onTab(next)
    document.getElementById(`usage-tab-${next}`)?.focus()
  }
  return (
    <div className="usage-tabs" role="tablist" aria-label="Where it went" onKeyDown={onTabKey}>
      {TABS.map(([id, name]) => (
        <button
          key={id}
          id={`usage-tab-${id}`}
          type="button"
          role="tab"
          className="tab"
          aria-selected={id === tab}
          aria-controls="usage-where"
          tabIndex={id === tab ? 0 : -1}
          onClick={() => onTab(id)}
        >
          {name}
        </button>
      ))}
    </div>
  )
}

/** Under the models' table, where KOLONİ asked a model itself. */
function Itself({ usage }: { usage: Usage }) {
  // shortcut: a model's row counts KOLONİ's own requests among its agents and `by_model` does not say how many; give
  // its rows their own count if two models' requests are to be told apart.
  const itself = usage.by_start.find(row => row.started_by === 'koloni')
  return itself ? <p className="usage-note">Agents here include {started(itself)}, in no message.</p> : null
}

/**
 * Where it went: one list in three ways - by chat, by model, by who started it - the most first, by tokens or money as the
 * days above are. Five at first; all of them on a press; or as a table with every number, sorted by its headings.
 */
export function Where({
  usage,
  spent,
  by,
  here,
  view,
  onOpen,
}: {
  usage: Usage
  spent: Record<Tab, Spent[]>
  by: By
  /** The project "This project" is: its chats need no name of it beside them. */
  here: Project | null
  view: View
  onOpen: Open
}) {
  const [tab, setTab] = useState<Tab>('chats')
  const [every, setEvery] = useState(false)
  const [table, setTable] = useState(false)
  const [, , label, first] = TABS.find(([id]) => id === tab)!
  const rows = spent[tab]
  return (
    <section aria-label="Where it went">
      <div className="usage-line">
        <h3>Where it went</h3>
        <Tabs tab={tab} onTab={setTab} />
      </div>
      <div id="usage-where" role="tabpanel" aria-labelledby={`usage-tab-${tab}`}>
        {rows.length === 0 ? (
          <p className="muted usage-none">
            {usage.by_model.length === 0
              ? 'No agent ran in this period. What your next message uses shows up here.'
              : 'No chat ran in this period.'}
          </p>
        ) : table ? (
          <UsageTable
            key={tab}
            label={label}
            first={first}
            cost
            rows={rows.map(row => ({
              ...row,
              key: row.view.id!,
              name: (
                <>
                  <button
                    type="button"
                    className={row.mono ? 'usage-open mono' : 'usage-open'}
                    onClick={event => onOpen(row.view, event.currentTarget)}
                  >
                    {row.text}
                  </button>
                  {!(here && tab === 'chats') && tab !== 'who' && <span className="muted"> · {row.sub}</span>}
                </>
              ),
            }))}
          />
        ) : (
          <Bars rows={every ? rows : rows.slice(0, FIRST)} by={by} here={!!here} view={view} onOpen={onOpen} />
        )}
        {table && tab === 'models' && <Itself usage={usage} />}
        {rows.length > 0 && (
          <div className="usage-under">
            {rows.length > FIRST && !table && (
              <button type="button" className="usage-open" onClick={() => setEvery(!every)}>
                {every ? `Show the first ${FIRST}` : `Show all ${rows.length}`}
              </button>
            )}
            <button type="button" className="usage-open" onClick={() => setTable(!table)}>
              {table ? 'As bars' : 'As a table'}
            </button>
          </div>
        )}
      </div>
    </section>
  )
}
