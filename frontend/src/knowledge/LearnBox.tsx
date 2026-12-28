import { Brain } from '@phosphor-icons/react'
import { type FormEvent, useId, useState } from 'react'
import { errorText } from '../api/client'
import type { Provider } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { KINDS, kindOf, sourceOf } from './kind'
import { type Changed, SourceSettings } from './SourceSettings'

/** The one box: what is typed says what it is, and Learn adds it and learns it. */
export function LearnBox({
  providers,
  onLearn,
}: {
  providers: Provider[]
  /** Throws with the server's reason: what was typed stays. */
  onLearn: (source: string, changed: Changed) => Promise<void>
}) {
  const id = useId()
  const [typed, setTyped] = useState('')
  const [settings, setSettings] = useState(false)
  const [changed, setChanged] = useState<Changed>({})
  const [busy, setBusy] = useState(false)
  const [refused, setRefused] = useState<string | null>(null)
  const source = typed.trim() && sourceOf(typed)
  const kind = source ? kindOf(source) : null
  const Mark = kind ? KINDS[kind].icon : Brain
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
