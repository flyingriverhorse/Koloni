import { Brain } from '@phosphor-icons/react'
import { type FormEvent, useEffect, useId, useState } from 'react'
import { errorText } from '../api/client'
import type { KnowledgeLearner, Provider } from '../api/types'
import { tokenPaid } from '../models/cards'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { readOwn, useOwn } from '../shell/settings/now'
import { KINDS, typedKind } from './kind'
import { type Changed, SourceSettings } from './SourceSettings'

/** The model that writes the guide, by its name, where its tokens are paid for; null where nothing is to be said. */
function paidWith(chosen: Changed['learn_with'], providers: Provider[], own?: KnowledgeLearner): string | null {
  if (!chosen) return own?.per_token ? own.name : null
  const provider = providers.find(one => one.id === chosen.provider_id)
  return provider && tokenPaid(provider) ? `${provider.name} · ${chosen.model_id}` : null
}

/** The one box: what is typed says what it is, and Learn adds it and learns it. */
export function LearnBox({
  providers,
  onLearn,
}: {
  providers: Provider[]
  /** Throws with the server's reason: what was typed stays. */
  onLearn: (typed: string, changed: Changed) => Promise<void>
}) {
  const id = useId()
  const [typed, setTyped] = useState('')
  const [settings, setSettings] = useState(false)
  const [changed, setChanged] = useState<Changed>({})
  const [busy, setBusy] = useState(false)
  const [refused, setRefused] = useState<string | null>(null)
  const source = typed.trim()
  const kind = source ? typedKind(source) : null
  const Mark = kind ? KINDS[kind].icon : Brain
  // Asked as something is typed: the Orchestrator's model may have changed since the page was opened.
  const asked = kind !== null
  useEffect(() => {
    if (asked) void readOwn('/knowledge-learner')
  }, [asked])
  const own = useOwn(s => s.read['/knowledge-learner'])
  const paid = kind === 'code' ? null : paidWith(changed.learn_with, providers, own)
  const learn = async (event: FormEvent) => {
    event.preventDefault()
    if (!source || busy) return
    setBusy(true)
    setRefused(null)
    try {
      await onLearn(source, changed)
      setTyped('')
      setChanged({})
      setSettings(false)
    } catch (err) {
      setRefused(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="learn-box" onSubmit={learn}>
      <div className="learn-box-in">
        <Mark size={18} aria-hidden="true" />
        <label className="visually-hidden" htmlFor={id}>
          What should KOLONİ learn?
        </label>
        <input
          id={id}
          autoComplete="off"
          placeholder="Learn a site, a folder, a file or a topic"
          value={typed}
          aria-describedby={kind ? `${id}-kind` : undefined}
          onChange={event => {
            setTyped(event.target.value)
            setRefused(null)
          }}
        />
        <Hint doc={GUIDE.knowledge}>
          KOLONİ reads it once and writes a short guide. Every agent in this project is told of it and opens it when its
          work touches it.
        </Hint>
        <button type="submit" className="btn btn-primary" disabled={!source || busy}>
          Learn
        </button>
      </div>
      {refused && (
        <p role="alert" className="alert">
          {refused}
        </p>
      )}
      {kind && (
        <div className="learn-box-under">
          <span id={`${id}-kind`} role="status">
            <b>{KINDS[kind].name}</b>, {KINDS[kind].note}
            {/* (Only the server sees the project's folders.) */}
            {kind === 'topic' && !/[\s:]/.test(source) && ' - or it reads this project’s folder of that name'}
            {paid && `. ${paid} writes the guide, paid per token.`}
          </span>
          <button type="button" className="link-btn" aria-expanded={settings} onClick={() => setSettings(!settings)}>
            Settings
          </button>
          {settings && (
            <div className="source-settings">
              <SourceSettings kind={kind} known={null} providers={providers} changed={changed} onChange={setChanged} />
            </div>
          )}
        </div>
      )}
    </form>
  )
}
