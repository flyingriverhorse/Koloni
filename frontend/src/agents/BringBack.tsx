import { useState } from 'react'
import { errorText } from '../api/client'
import type { Recipes } from '../api/types'

interface Props {
  /** The recipes as last read: the ready ones not here now are its `ready_gone`. */
  list: Recipes | string | null
  /** Puts them back: their names. */
  bringBack: () => Promise<string[]>
  /** Read the recipes again once they are back. */
  reload: () => void
  disabled: boolean
}

/** Under the recipes: "Bring back the ready recipes (…)" while one is missing, and what it brought back. */
export function BringBack({ list, bringBack, reload, disabled }: Props) {
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const gone = list && typeof list !== 'string' ? (list.ready_gone ?? []) : []
  const press = async () => {
    setBusy(true)
    setSaid(null)
    setError(null)
    try {
      const back = await bringBack()
      reload()
      setSaid(back.length ? `Brought back: ${back.join(', ')}.` : 'Every ready recipe is here already.')
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      {gone.length > 0 && (
        <button type="button" className="btn btn-small" disabled={disabled || busy} onClick={() => void press()}>
          Bring back the ready recipes ({gone.join(', ')})
        </button>
      )}
      {said && (
        <span role="status" className="muted">
          {said}
        </span>
      )}
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </>
  )
}
