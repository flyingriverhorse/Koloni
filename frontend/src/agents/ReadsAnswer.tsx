import { type CSSProperties, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ModelWindow, Provider, RoleModel } from '../api/types'
import { modelName } from '../shell/modelName'
import { Answer, NumberField } from './Answer'
import { type MayRun, mayRunOn, num, readsSaid, windowOf } from './reads'
import type { RoleValues } from './roleValues'

export interface WindowsProps {
  /** How much each model reads; undefined while read, "failed" where that failed. */
  windows?: ModelWindow[] | 'failed'
  /** The user's own number for a model that says none; null takes it away. */
  onSayWindow?: (providerId: string, modelId: string, tokens: number | null) => Promise<void>
  /** Where its agents at work run now: "<provider's name> <model>". */
  atWork?: ReadonlySet<string>
}

/** The app's "Summarise a long context at (%)" (Settings › How agents work). */
function useCompactAt(): number {
  // shortcut: 75 (app/agent/summary.py COMPACT_AT) until it is read, or where it can't be; pass it down if that shows.
  const [at, setAt] = useState(75)
  useEffect(() => {
    let live = true
    api.get<{ compact_at: number }>('/compaction').then(
      read => live && setAt(read.compact_at),
      () => {},
    )
    return () => {
      live = false
    }
  }, [])
  return at
}

/** A model's name; one its provider leaves unnamed is said so. */
const nameOf = (model: string) => (model ? modelName(model) : 'its default model')

/** A model's number, typed in place. */
function SetWindow({
  id,
  name,
  value,
  onSay,
  onClose,
}: {
  id: string
  name: string
  value: number | null
  onSay: (tokens: number | null) => void
  onClose: () => void
}) {
  return (
    <div className="ag-window-set">
      <NumberField
        id={id}
        label={`At most this many tokens ${name} reads`}
        value={value}
        placeholder="Not known"
        wrong="A whole number above zero, or empty for not known."
        onKeep={tokens => {
          onClose()
          onSay(tokens)
        }}
      >
        Kept on the model, for every role and chat on it. The model’s server refuses more than it can read.
      </NumberField>
      <button type="button" className="btn btn-small" onClick={onClose}>
        Close
      </button>
    </div>
  )
}

/** One model: its number beside a bar as long as it is of the most here, or that it is not known, set in place. */
function WindowRow({
  one,
  provider,
  most,
  windows,
  working,
  onSay,
}: {
  one: MayRun
  provider: string
  most: number
  windows: ModelWindow[]
  working: boolean
  onSay: (tokens: number | null) => void
}) {
  const [setting, setSetting] = useState(false)
  const found = windowOf(windows, one)
  const name = nameOf(one.model_id)
  return (
    <li className={working ? 'ag-window-now' : undefined}>
      <span>
        {name}
        <small className="muted">
          {provider}
          {working && ' · at work now'}
          {found && ` · ${found.yours ? 'set by you' : found.from}`}
        </small>
      </span>
      <i aria-hidden="true">
        <b style={{ '--part': `${((found?.tokens ?? 0) / most) * 100}%` } as CSSProperties} />
      </i>
      <span className="ag-window-n">
        {found && num(found.tokens)}
        {!setting && found?.yours !== false && (
          <button
            type="button"
            className="link-btn"
            aria-label={`${found ? 'Change' : 'Not known, set'} how much ${name} on ${provider} reads`}
            onClick={() => setSetting(true)}
          >
            {found ? 'Change' : 'not known, set it'}
          </button>
        )}
      </span>
      {setting && (
        <SetWindow
          id={`window-${one.provider_id}-${one.model_id}`}
          name={name}
          value={found?.tokens ?? null}
          onSay={onSay}
          onClose={() => setSetting(false)}
        />
      )}
    </li>
  )
}

/** How much it reads: a role has no number of its own - each agent reads what the model it runs on reads. */
export function ReadsAnswer({
  values,
  providers,
  runs,
  isLead,
  windows,
  onSayWindow,
  atWork,
}: WindowsProps & { values: RoleValues; providers: Provider[]; runs?: RoleModel; isLead: boolean }) {
  const at = useCompactAt()
  const [error, setError] = useState<string | null>(null)
  const read = typeof windows === 'object' ? windows : undefined
  const may = mayRunOn(values, providers, runs, isLead)
  const tokens = (one: MayRun) => (read && windowOf(read, one)?.tokens) ?? 0
  const most = Math.max(1, ...may.map(tokens))
  const providerName = (id: string) => providers.find(one => one.id === id)?.name ?? 'a provider no longer set up'
  const say = (one: MayRun) => (n: number | null) => {
    setError(null)
    onSayWindow?.(one.provider_id, one.model_id, n).catch((err: Error) => setError(err.message))
  }
  return (
    <Answer title="How much it reads" now={readsSaid(may, read)}>
      <span className="choice-note">
        Each agent reads as much as the model it runs on. When the model changes, this changes by itself.
      </span>
      {windows === undefined && <span className="choice-note">Looking up what the models read…</span>}
      {windows === 'failed' && <span className="choice-note">Could not look up what the models read.</span>}
      {read && (
        <ul className="ag-windows" aria-label="How much each model reads, in tokens">
          {[...may]
            .sort((a, b) => tokens(b) - tokens(a))
            .map(one => (
              <WindowRow
                key={`${one.provider_id} ${one.model_id}`}
                one={one}
                provider={providerName(one.provider_id)}
                most={most}
                windows={read}
                working={!!atWork?.has(`${providerName(one.provider_id)} ${one.model_id}`)}
                onSay={say(one)}
              />
            ))}
        </ul>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <span className="choice-note">
        Past {at}% of it KOLONİ summarizes the older part, unless its CLI keeps its own session and does that itself.
        Where it is not known, there is no fullness meter and KOLONİ doesn’t summarize early.
      </span>
      <details className="more">
        <summary>Learn more</summary>
        <div className="role-learn">
          <p>The % is in Settings › How agents work › More (“Summarise a long context at (%)”).</p>
          <p>KOLONİ also keeps what it sends under a fixed size, dropping the oldest tool output first.</p>
          <p>
            A model reached over an API that says it’s full gets its older part summarized then. A CLI that keeps its
            own session summarizes itself.
          </p>
        </div>
      </details>
    </Answer>
  )
}
