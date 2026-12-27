import { type CSSProperties, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { api } from '../api/client'
import type { ModelWindow, Provider, RoleModel } from '../api/types'
import { modelName } from '../shell/modelName'
import { Answer, NumberField } from './Answer'
import { LEAST, type MayRun, MOST, mayRunOn, num, readsSaid, windowOf } from './reads'
import type { RoleValues } from './roleValues'

export interface WindowsProps {
  /** How much each model reads; undefined while read, "failed" where that failed. */
  windows?: ModelWindow[] | 'failed'
  /** The user's own number for a model, before what is found; null takes it away. */
  onSayWindow?: (providerId: string, modelId: string, tokens: number | null) => Promise<void>
  /** Where its agents at work run now: "<provider's name> <model>". */
  atWork?: ReadonlySet<string>
}

/** The app's "Summarise a long context at" (Settings › How agents work). */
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

/** A model's number as it counts now (`windowOf`). */
type Found = ReturnType<typeof windowOf>

/** A model's number, typed in place. */
function SetWindow({
  id,
  name,
  found,
  onSay,
  onClose,
}: {
  id: string
  name: string
  found: Found
  onSay: (tokens: number | null) => void
  onClose: () => void
}) {
  return (
    <div
      className="ag-window-set"
      onKeyDownCapture={e => {
        if (e.key !== 'Escape') return
        e.stopPropagation()
        onClose()
      }}
    >
      <NumberField
        id={id}
        label={`At most this many tokens ${name} reads`}
        value={found?.yours ? found.tokens : null}
        placeholder={found?.automatic ? num(found.automatic) : 'Not known'}
        wrong={`No model reads that: type a number from ${num(LEAST)} to ${num(MOST)}, or leave it empty for the automatic one.`}
        least={LEAST}
        most={MOST}
        onKeep={tokens => {
          onClose()
          onSay(tokens)
        }}
      >
        Kept on the model, for every role and chat on it, and used before the automatic number. The model’s server
        refuses more than it can read.
      </NumberField>
      {/* (Pressed, it does not take the focus first: a field that is left is kept.) */}
      <button
        type="button"
        className="btn btn-small"
        data-discard
        onMouseDown={e => e.preventDefault()}
        onClick={onClose}
      >
        Close
      </button>
    </div>
  )
}

/** Takes your number away: the one found counts again, or none where none is. */
function BackToAutomatic({ found, of, onSay }: { found: Found; of: string; onSay: (tokens: null) => void }) {
  if (!found?.yours) return null
  const words = `Back to automatic (${found.automatic ? num(found.automatic) : 'not known'})`
  return (
    <button
      type="button"
      className="link-btn ag-window-back"
      aria-label={`${words}: how much ${of} reads`}
      onClick={() => onSay(null)}
    >
      {words}
    </button>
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
  const row = useRef<HTMLLIElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const found = windowOf(windows, one)
  const name = nameOf(one.model_id)
  const of = `${name} on ${provider}`
  // (Closed from inside, the focus goes back to what opened it - once the field is gone: left before, it would be kept.)
  const close = () => {
    const inside = row.current?.contains(document.activeElement)
    flushSync(() => setSetting(false))
    if (inside) button.current?.focus()
  }
  return (
    <li ref={row} className={working ? 'ag-window-now' : undefined}>
      <span>
        {name}
        <small className="muted">
          {provider}
          {working && ' · at work now'}
          {found && ` · ${found.from}`}
        </small>
      </span>
      <i aria-hidden="true">
        <b style={{ '--part': `${((found?.tokens ?? 0) / most) * 100}%` } as CSSProperties} />
      </i>
      <span className="ag-window-n">
        {found && num(found.tokens)}
        {!setting && (
          <button
            ref={button}
            type="button"
            className="link-btn"
            aria-label={`${found ? 'Change' : 'Not known, set'} how much ${of} reads`}
            onClick={() => setSetting(true)}
          >
            {found ? 'Change' : 'not known, set it'}
          </button>
        )}
      </span>
      {setting ? (
        <SetWindow
          id={`window-${one.provider_id}-${one.model_id}`}
          name={name}
          found={found}
          onSay={onSay}
          onClose={close}
        />
      ) : (
        <BackToAutomatic found={found} of={of} onSay={onSay} />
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
  const [said, setSaid] = useState<{ text: string; one: MayRun; was: number | null; now: number | null } | null>(null)
  const read = typeof windows === 'object' ? windows : undefined
  const may = mayRunOn(values, providers, runs, isLead)
  const tokens = (one: MayRun) => (read && windowOf(read, one)?.tokens) ?? 0
  const most = Math.max(1, ...may.map(tokens))
  const providerName = (id: string) => providers.find(one => one.id === id)?.name ?? 'a provider no longer set up'
  const yours = (one: MayRun) => {
    const found = read && windowOf(read, one)
    return found?.yours ? found.tokens : null
  }
  const say =
    (one: MayRun, taken = false) =>
    (now: number | null) => {
      const [name, was] = [nameOf(one.model_id), yours(one)]
      const text = now
        ? `${name} reads at most ${num(now)} tokens, saved.`
        : `${name}: the automatic number again, saved.`
      setError(null)
      setSaid(null)
      onSayWindow?.(one.provider_id, one.model_id, now).then(
        () => setSaid({ text: taken ? 'Taken back.' : text, one, was: taken ? now : was, now }),
        (err: Error) => setError(err.message),
      )
    }
  // (Read again and not as it was left: changed since, or taken back already.)
  const undo = said && said.was !== said.now && yours(said.one) === said.now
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
      <div role="status" className={said ? 'ag-saved' : undefined}>
        {said && <span>{said.text}</span>}
        {undo && (
          <button type="button" className="link-btn" onClick={() => say(said.one, true)(said.was)}>
            Undo
          </button>
        )}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <span className="choice-note">
        Past {at}% of it KOLONİ summarizes the older part, unless its CLI goes on in a session of its own: that is the
        CLI’s. Where it is not known, there is no fullness meter and KOLONİ doesn’t summarize early.
      </span>
      <details className="more">
        <summary>Learn more</summary>
        <div className="role-learn">
          <p>The % is in Settings › How agents work (“Summarise a long context at”, under Rarely needed).</p>
          <p>KOLONİ also keeps what it sends under a fixed size, dropping the oldest tool output first.</p>
          <p>
            A model reached over an API that says it’s full gets its older part summarized then. KOLONİ never summarizes
            a CLI’s own session.
          </p>
        </div>
      </details>
    </Answer>
  )
}
