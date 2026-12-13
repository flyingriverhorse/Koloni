import type { RecipeGraph } from '../api/types'
import { FIX_ROUNDS } from '../shell/sections/AfterChange'
import { CHECK_PARTS, type Checks, ownChecks, roundsChosen, setChecks } from './recipeGraph'

/**
 * S5c (plan decision 16): the recipe's Checks step - locked, always its last: what KOLONİ checks before its work is done. It follows
 * Settings' After a change unless set for this recipe: each part on or off, and its Fix rounds (0: check only).
 */
export function ChecksPanel({
  graph,
  readOnly,
  onChange,
}: {
  graph: RecipeGraph
  readOnly: boolean
  onChange: (graph: RecipeGraph) => void
}) {
  const checks = graph.checks ?? null
  const set = (next: Checks | null) => onChange(setChecks(graph, next))
  return (
    <aside className="role-panel recipe-panel" aria-label="Recipe part Checks">
      <h3>Checks - the end of this recipe</h3>
      <div className="muted">
        Since 0.2.0 KOLONİ runs no check at a recipe’s end: each step’s agents run their tests, and the Orchestrator
        runs the main check once it takes the work in.
      </div>
      <fieldset className="recipe-rows" disabled={readOnly}>
        <label className="recipe-check">
          <input type="radio" name="recipe-checks" checked={!checks} onChange={() => set(null)} />
          <span>
            Follow Settings
            <small className="muted">
              {' '}
              After a change in Settings › When the work is done: Test and review, Tests only or Nothing
            </small>
          </span>
        </label>
        <label className="recipe-check">
          <input type="radio" name="recipe-checks" checked={!!checks} onChange={() => set(checks ?? ownChecks())} />
          <span>Set for this recipe</span>
        </label>
        {checks && (
          <>
            {CHECK_PARTS.map(([part, name, said]) => (
              <label key={part} className="recipe-check recipe-check-part">
                <input
                  type="checkbox"
                  checked={checks[part]}
                  onChange={e => set({ ...checks, [part]: e.target.checked })}
                />
                <span>
                  {name}
                  <small className="muted"> {said}</small>
                </span>
              </label>
            ))}
            <label className="recipe-row">
              <span className="muted">Fix rounds</span>
              <select
                className="input"
                aria-label="Fix rounds"
                value={checks.fix_rounds ?? ''}
                onChange={e => set({ ...checks, fix_rounds: roundsChosen(e.target.value) })}
              >
                <option value="">Settings’</option>
                <option value="until">until it passes</option>
                <option value="0">0 - check only</option>
                {FIX_ROUNDS.map(n => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
      </fieldset>
    </aside>
  )
}
