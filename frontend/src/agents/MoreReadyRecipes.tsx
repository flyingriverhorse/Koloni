import { useState } from 'react'
import { errorText } from '../api/client'
import type { ReadyAdded, Recipes } from '../api/types'
import { agentsLine, summary } from './recipeGraph'

interface Props {
  /** The recipes as last read: the ready ones not here now are its `ready_gone`, each drawn. */
  list: Recipes | string | null
  /** Adds these by name (none: each one not here): what was added, and what was not with why. */
  add: (names?: string[]) => Promise<ReadyAdded>
  /** Read the recipes again once they are added. */
  reload: () => void
  disabled: boolean
}

// (`busy` while Add all is under way: a recipe's name is never empty.)
const ALL = ''

const saidOf = ({ added, skipped }: ReadyAdded) =>
  [added.length ? `Added: ${added.join(', ')}.` : '', ...Object.values(skipped)].filter(Boolean).join(' ') ||
  'Every ready recipe is here already.'

/** Under the recipes, folded: "More ready recipes (N)" - each ready recipe not here with its summary and Add, and
 *  Add all at the foot; what was added said after. */
export function MoreReadyRecipes({ list, add, reload, disabled }: Props) {
  const [busy, setBusy] = useState<string | null>(null)
  const [said, setSaid] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const more = list && typeof list !== 'string' ? (list.ready_gone ?? []) : []
  const press = async (names?: string[]) => {
    setBusy(names ? names[0] : ALL)
    setSaid(null)
    setError(null)
    try {
      const done = await add(names)
      reload()
      setSaid(saidOf(done))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(null)
    }
  }
  // (One add at a time: a second press waits for the first one's answer.)
  const off = disabled || busy !== null
  return (
    <>
      {more.length > 0 && (
        <details className="more recipe-more">
          <summary>More ready recipes ({more.length})</summary>
          <ul aria-label="More ready recipes">
            {more.map(recipe => (
              <li key={recipe.name}>
                <span>
                  <b>{recipe.name}</b>
                  <span className="muted">
                    {summary(recipe.graph)}
                    {agentsLine(recipe)}
                  </span>
                </span>
                <button
                  type="button"
                  className="btn btn-small"
                  aria-label={`Add ${recipe.name}`}
                  disabled={off}
                  onClick={() => void press([recipe.name])}
                >
                  {busy === recipe.name ? 'Adding…' : 'Add'}
                </button>
              </li>
            ))}
          </ul>
          <button type="button" className="btn btn-small" disabled={off} onClick={() => void press()}>
            {busy === ALL ? 'Adding…' : 'Add all'}
          </button>
        </details>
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
