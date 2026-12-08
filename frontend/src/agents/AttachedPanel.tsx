import type { Provider, RecipeGraph, RoleModel } from '../api/types'
import type { LoadModels } from '../models/ModelNameInput'
import { CandidateRows, EvolveRows } from './CandidateRows'
import {
  type AttachedKind,
  MARKS,
  attach,
  attachWhy,
  attachedOf,
  changeAttached,
  changeStep,
  combId,
  detach,
  moveAttached,
  nameOf,
} from './recipeGraph'

const WORD: Record<AttachedKind, string> = { candidates: 'Candidates', evolve: 'Evolve' }

/** Candidates or Evolve on a step, chosen apart from its step: how many, their models, an Evolve's rounds and target, the step
 * it is on, and Take it off. Off on a ready recipe. */
export function AttachedPanel({
  graph,
  stepId,
  problems = [],
  readOnly,
  usual,
  onChange,
  onChoose,
  providers = [],
  models,
  onModels,
}: {
  graph: RecipeGraph
  stepId: string
  /** What the save said at its step: about these numbers and models too. */
  problems?: string[]
  readOnly: boolean
  /** Settings' Evolve rounds. */
  usual: number
  onChange: (graph: RecipeGraph) => void
  onChoose: (id: string | null) => void
  providers?: Provider[]
  models?: Record<string, RoleModel>
  onModels?: LoadModels
}) {
  const was = attachedOf(graph, stepId)
  const who = graph.steps.find(one => one.id === stepId)?.who
  if (!was || !who || !('candidates' in who)) return null
  const name = nameOf(graph, stepId)
  const word = WORD[was.kind]
  // (Where it may go is asked with it taken off here: another step of its own group is no second one.)
  const left = detach(graph, stepId)
  return (
    <aside className="role-panel recipe-panel" aria-label={`${word} on ${name}`}>
      <h3>
        <span aria-hidden="true">{MARKS[was.kind]}</span> {word} on {name}
      </h3>
      <div className="muted">
        {was.kind === 'evolve'
          ? `${name} is done by ${was.most} candidates each round, each in a copy of its own; the best one starts the next round.`
          : `${name} is done by ${was.most} candidates, each in a copy of its own; the best one goes on.`}
      </div>
      {problems.length > 0 && (
        <ul role="alert" className="alert recipe-said">
          {problems.map(said => (
            <li key={said}>{said}</li>
          ))}
        </ul>
      )}
      <fieldset className="recipe-rows" disabled={readOnly}>
        <CandidateRows
          who={who}
          onWho={next => onChange(changeStep(graph, stepId, { who: next }))}
          providers={providers}
          models={models}
          onModels={onModels}
        />
        {was.kind === 'evolve' && (
          <EvolveRows
            who={who}
            onWho={next => onChange(changeStep(graph, stepId, { who: next }))}
            rounds={was.rounds}
            onRounds={rounds => onChange(changeAttached(graph, stepId, { rounds }))}
            usual={usual}
          />
        )}
        <label className="recipe-row">
          <span className="muted">On step</span>
          <select
            className="input"
            aria-label="On step"
            value={stepId}
            onChange={e => {
              onChange(moveAttached(graph, stepId, e.target.value))
              onChoose(combId(e.target.value))
            }}
          >
            {graph.steps.map(step => {
              const why = step.id === stepId ? null : attachWhy(left, step.id, was.kind)
              return (
                <option key={step.id} value={step.id} disabled={!!why}>
                  {why ? `${step.name} (${why})` : step.name}
                </option>
              )
            })}
          </select>
        </label>
      </fieldset>
      {!readOnly && (
        <button
          type="button"
          className="btn btn-small btn-danger"
          onClick={() => {
            onChange(detach(graph, stepId))
            onChoose(stepId)
          }}
        >
          Take it off
        </button>
      )}
    </aside>
  )
}

const TITLES: Record<AttachedKind, (usual: number) => string> = {
  candidates: () => 'Several agents of the step’s role try it, each in a copy; the best goes on',
  evolve: usual =>
    `Candidates round after round: the best is kept until one beats it - up to ${usual} rounds (Settings)`,
}

/** + Candidates and + Evolve: on the chosen step, its panel opened; off with why where it may not go. */
export function AttachTools({
  graph,
  stepId,
  readOnly,
  usual,
  onChange,
  onChoose,
}: {
  graph: RecipeGraph
  stepId: string | null
  readOnly: boolean
  usual: number
  onChange: (graph: RecipeGraph) => void
  onChoose: (id: string) => void
}) {
  const who = graph.steps.find(one => one.id === stepId)?.who
  // (A role's own "At most" goes as they are attached: the two cannot be one step.)
  const most = who && 'role' in who && (who.most ?? 1) > 1 ? ` - its “At most ${who.most} agents” goes` : ''
  return (['candidates', 'evolve'] as const).map(kind => {
    const why = attachWhy(graph, stepId, kind)
    return (
      <button
        key={kind}
        type="button"
        className="recipe-tool"
        title={why ?? `${TITLES[kind](usual)}${most}`}
        disabled={readOnly || !!why}
        onClick={() => {
          if (stepId === null) return
          onChange(attach(graph, stepId, kind, usual))
          onChoose(combId(stepId))
        }}
      >
        + {WORD[kind]}
      </button>
    )
  })
}
