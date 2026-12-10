import { useId } from 'react'
import type { CandidateModel, Provider, RoleModel } from '../api/types'
import { type LoadModels, ModelNameInput } from '../models/ModelNameInput'
import type { Who } from './recipeGraph'

type Candidates = Extract<Who, { candidates: string }>

/** Candidates' rows: how many, and whose models they run on. */
export function CandidateRows({
  who: candidates,
  onWho,
  providers,
  models,
  onModels,
}: {
  who: Candidates
  onWho: (who: Who) => void
  providers: Provider[]
  models?: Record<string, RoleModel>
  onModels?: LoadModels
}) {
  // The user's model for each candidate, from the providers agents may use.
  const picks = Array.isArray(candidates.models) ? candidates.models : null
  const guided = providers.filter(p => p.for_agents && p.enabled !== false)
  // One whose agent of this role works in the project itself (`step` false, as the spawn refuses it) cannot be a candidate.
  const runOn = models?.[candidates.candidates]?.run_on
  const inCopy = (id: string) => runOn?.find(r => r.provider_id === id)?.step !== false
  const setPick = (at: number, pick: CandidateModel) =>
    picks && onWho({ ...candidates, models: picks.map((one, i) => (i === at ? pick : one)) })

  /** Each candidate's provider and model, as the user picks them. */
  const picksRow = (picks: CandidateModel[]) => (
    <div className="recipe-row" role="group" aria-label="Each candidate’s model">
      <span className="muted">Each</span>
      <div className="recipe-nexts">
        {picks.map((pick, at) => (
          <span key={at} className="role-tier-range">
            <select
              className="input"
              aria-label={`Candidate ${at + 1}’s provider`}
              value={pick.provider_id}
              onChange={e => setPick(at, { provider_id: e.target.value, model_id: null })}
            >
              {!guided.some(p => p.id === pick.provider_id) && (
                <option value={pick.provider_id}>not one agents may use</option>
              )}
              {guided.map(p => (
                <option key={p.id} value={p.id} disabled={!inCopy(p.id)}>
                  {inCopy(p.id) ? p.name : `${p.name} (can’t run in a recipe’s copy)`}
                </option>
              ))}
            </select>
            <ModelNameInput
              label={`Candidate ${at + 1}’s model`}
              value={pick.model_id ?? ''}
              placeholder={guided.find(p => p.id === pick.provider_id)?.default_model ?? 'The provider’s default'}
              providerId={pick.provider_id}
              loadModels={onModels}
              quiet
              onChange={value => setPick(at, { ...pick, model_id: value.trim() || null })}
            />
            {picks.length > 1 && (
              <button
                type="button"
                className="btn btn-small"
                aria-label={`Remove candidate ${at + 1}’s model`}
                onClick={() => onWho({ ...candidates, models: picks.filter((_, i) => i !== at) })}
              >
                ×
              </button>
            )}
          </span>
        ))}
        {picks.length < candidates.most && (
          <button
            type="button"
            className="btn btn-small"
            onClick={() => onWho({ ...candidates, models: [...picks, picks[picks.length - 1]] })}
          >
            + Candidate {picks.length + 1}
          </button>
        )}
        <span className="muted">Candidate 1 runs on the first, and so on; any past these on the role’s model.</span>
      </div>
    </div>
  )

  return (
    <>
      <label className="recipe-row">
        <span className="muted">How many</span>
        <select
          className="input"
          aria-label="How many candidates"
          value={candidates.most}
          onChange={e => {
            const most = Number(e.target.value)
            // (Your list holds one model a candidate at most: one past it is cut, or the save is refused.)
            onWho({
              ...candidates,
              most,
              models: Array.isArray(candidates.models) ? candidates.models.slice(0, most) : candidates.models,
            })
          }}
        >
          {[2, 3, 4, 5].map(n => (
            <option key={n} value={n}>
              {n} candidates
            </option>
          ))}
        </select>
      </label>
      {/* Whose the candidates' models are - the Lead's to pick (as nothing is said, "auto" is left out of the file), the role's, or yours. */}
      <label className="recipe-row">
        <span className="muted">Models</span>
        <select
          className="input"
          aria-label="Models"
          value={Array.isArray(candidates.models) ? 'each' : (candidates.models ?? 'auto')}
          onChange={e => {
            const how = e.target.value
            onWho({
              ...candidates,
              models:
                how === 'each'
                  ? [{ provider_id: (guided.find(p => inCopy(p.id)) ?? guided[0])?.id ?? '', model_id: null }]
                  : (how as 'auto' | 'same'),
            })
          }}
        >
          <option value="auto">Auto, the Orchestrator picks</option>
          <option value="same">Same model</option>
          <option value="each" disabled={guided.length === 0 && !picks}>
            I pick each
          </option>
        </select>
      </label>
      {picks && picksRow(picks)}
    </>
  )
}

/** An Evolve's own rows: its rounds in all (stored one fewer, as times back), and the score that ends them. */
export function EvolveRows({
  who: candidates,
  onWho,
  rounds,
  onRounds,
  usual,
}: {
  who: Candidates
  onWho: (who: Who) => void
  rounds: number
  onRounds: (rounds: number) => void
  /** Settings' Evolve rounds, where a new Evolve starts. */
  usual: number
}) {
  const id = useId()
  return (
    <>
      <div className="recipe-row">
        <label className="muted" htmlFor={`${id}-rounds`}>
          Rounds
        </label>
        <div className="recipe-nexts">
          <select id={`${id}-rounds`} className="input" value={rounds} onChange={e => onRounds(Number(e.target.value))}>
            {[2, 3, 4, 5, 6].map(n => (
              <option key={n} value={n}>
                up to {n} rounds
              </option>
            ))}
          </select>
          {rounds === usual && <span className="muted">as in Settings</span>}
        </div>
      </div>
      {/* Its rounds stop once the picked one scores this much; empty: every round runs. */}
      <div className="recipe-row">
        <label className="muted" htmlFor={`${id}-target`}>
          Target
        </label>
        <div className="recipe-nexts">
          <input
            id={`${id}-target`}
            className="input"
            type="number"
            min={0}
            max={100}
            aria-label="Target score"
            aria-describedby={`${id}-measure`}
            placeholder="none: every round runs"
            value={candidates.target ?? ''}
            onChange={e =>
              onWho({
                ...candidates,
                target: e.target.value === '' ? null : Math.min(100, Math.max(0, Math.round(Number(e.target.value)))),
              })
            }
          />
          <span id={`${id}-measure`} className="muted">
            A measure command's number - with none, the Judge's score
          </span>
        </div>
      </div>
    </>
  )
}
