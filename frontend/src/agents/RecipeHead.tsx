import { useState } from 'react'
import type { Recipe, Team } from '../api/types'

/** "Web app", "Web app and Docs", "Web app, Docs and Quality". */
const joined = (names: string[]) =>
  names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0]

/** What Delete asks before the recipe goes: the teams that lose their default recipe, a folder's file, how a ready one comes back. */
function askAgain(recipe: Recipe, teams: Team[]) {
  const losing = teams.filter(team => !recipe.project_id && team.default_recipe_id === recipe.id).map(team => team.name)
  const what = recipe.project_id
    ? 'Its file in .koloni/recipes goes too.'
    : losing.length
      ? `${joined(losing)} will have no default recipe.`
      : null
  return [`Delete ${recipe.name}?`, what, recipe.ready ? 'You can add it again from More ready recipes.' : null]
    .filter(Boolean)
    .join(' ')
}

interface Props {
  /** The recipe's name as the board holds it. */
  name: string
  /** The saved recipe the board holds a copy of; null: a new one, not saved yet. */
  from: Recipe | null
  /** Whose default recipe each team's is: Delete names the teams that lose theirs. */
  teams: Team[]
  /** The folder open now: a new recipe may be kept in its `.koloni/recipes/`. */
  projectId: string | null
  inFolder: boolean
  onInFolder: (inFolder: boolean) => void
  onName: (name: string) => void
  onDelete: (recipe: Recipe) => void
  onCopy: () => void
  /** Null: nothing to save with. */
  onSave: (() => void) | null
}

/** Over the board: its name, where a new one is kept, Delete (asked again first), Copy it and Save recipe (not on a ready one). */
export function RecipeHead({
  name,
  from,
  teams,
  projectId,
  inFolder,
  onInFolder,
  onName,
  onDelete,
  onCopy,
  onSave,
}: Props) {
  const [deleting, setDeleting] = useState(false)
  const readOnly = !!from?.ready
  return (
    <div className="recipe-head">
      <input
        className="input recipe-name"
        aria-label="Recipe’s name"
        maxLength={60}
        value={name}
        disabled={readOnly}
        onChange={e => onName(e.target.value)}
      />
      {from === null && projectId && (
        <select
          className="input"
          aria-label="Where it is kept"
          value={inFolder ? 'folder' : 'koloni'}
          onChange={e => onInFolder(e.target.value === 'folder')}
        >
          <option value="koloni">Kept in KOLONİ, for every folder</option>
          <option value="folder">Kept in this folder’s .koloni/recipes (in git)</option>
        </select>
      )}
      <span className="grow" />
      {/* Said again before it goes (as a team is). */}
      {from && deleting ? (
        <span className="agents-new-team">
          <span>{askAgain(from, teams)}</span>
          <button type="button" className="btn btn-small btn-danger" onClick={() => onDelete(from)}>
            Delete recipe
          </button>
          {/* (The Delete pressed is gone: the focus is here, not on the page.) */}
          <button type="button" className="btn btn-small" autoFocus onClick={() => setDeleting(false)}>
            Cancel
          </button>
        </span>
      ) : (
        from && (
          <button type="button" className="btn btn-small" onClick={() => setDeleting(true)}>
            Delete
          </button>
        )
      )}
      <button type="button" className="btn btn-small" onClick={onCopy}>
        Copy it
      </button>
      {!readOnly && (
        <button
          type="button"
          className="btn btn-small btn-primary"
          disabled={!onSave}
          onClick={() => {
            setDeleting(false) // (saved, not deleted: the question goes)
            onSave?.()
          }}
        >
          Save recipe
        </button>
      )}
    </div>
  )
}
