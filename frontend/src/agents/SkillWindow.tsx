import { useState } from 'react'
import type { SkillRecordRow } from '../api/types'
import { modelName } from '../shell/modelName'
import { count } from '../tools/paste'
import { money } from '../usage/cost'
import { titleOf } from './agentStatus'

/** A row of the record says how its models did only from this many jobs (app/teams/record.py SCORED_FROM). */
const ENOUGH_JOBS = 5

const MEASURES = ['Taken in', 'Cost', 'Steps'] as const
type Measure = (typeof MEASURES)[number]

/** A row's provider, model and role, as far as the record has them. */
const whereOf = (row: SkillRecordRow) =>
  `${row.provider_name ?? 'a provider not on record'} · ${row.model_id ? modelName(row.model_id) : 'a model not on record'} · ${titleOf(row.role_name)}`
/** A row's number in words, by what the bars show. */
const saidOf = (row: SkillRecordRow, measure: Measure) =>
  measure === 'Taken in'
    ? `${row.taken_in}/${row.agents}`
    : measure === 'Cost'
      ? money(row.cost)
      : row.steps === null
        ? '–'
        : `${Math.round(row.steps)} steps`
/** How the models did with a skill, a bar a row - jobs taken in, middle cost or steps - from five jobs on; data, no judgment. */
export function SkillBars({ rows }: { rows: SkillRecordRow[] }) {
  const [measure, setMeasure] = useState<Measure>('Taken in')
  if (rows.length === 0) return <p className="muted provider-note">No agent read it in the last 30 days.</p>
  const of = (row: SkillRecordRow) => (measure === 'Cost' ? (row.cost?.amount ?? null) : row.steps)
  const most = Math.max(0, ...rows.filter(row => row.agents >= ENOUGH_JOBS).map(row => of(row) ?? 0))
  return (
    <div className="skill-bars">
      <div className="skill-measures" role="group" aria-label="What the bars show">
        {MEASURES.map(one => (
          <button
            key={one}
            type="button"
            className="btn btn-small"
            aria-pressed={measure === one}
            onClick={() => setMeasure(one)}
          >
            {one}
          </button>
        ))}
      </div>
      {rows.map(row => {
        const where = whereOf(row)
        const value = measure === 'Taken in' ? row.taken_in : of(row)
        const said = saidOf(row, measure)
        const enough = row.agents >= ENOUGH_JOBS
        return (
          <div key={where} className="skill-bar">
            <span className="mono">{where}</span>
            {enough && value !== null ? (
              <meter
                className="budget-meter"
                aria-label={`${where}: ${measure.toLowerCase()}`}
                min={0}
                max={(measure === 'Taken in' ? row.agents : most) || 1}
                value={value}
              />
            ) : (
              <span />
            )}
            <span className="mono">{enough ? said : '< 5 jobs'}</span>
            <span className="muted">{count(row.agents, 'job')}</span>
          </div>
        )
      })}
      <p className="muted provider-note">30 days · Data, not an instruction.</p>
    </div>
  )
}
