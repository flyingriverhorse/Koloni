import { useState } from 'react'
import type { Role, Skill, SkillRecordRow } from '../api/types'
import { modelName } from '../shell/modelName'
import { money } from '../usage/cost'
import { titleOf } from './agentStatus'

/** A row of the record says how its models did only from this many jobs (app/teams/record.py SCORED_FROM). */
const ENOUGH_JOBS = 5

/**
 * What a role lacks of what a skill's `allowed-tools` asks (skills.py `lacking`): a group none of whose tools it
 * has on - one switched off on the Tools page is not had - and an MCP server it is not given, or one switched off
 * (`serversOff`, as skills_mixin `_skill_split` has it).
 */
export function lacking(
  skill: Skill,
  role: Pick<Role, 'tools' | 'mcp'>,
  off: string[],
  serversOff: string[] = [],
): string[] {
  const has = (tool: string) => role.tools.includes(tool) && !off.includes(tool)
  return [
    ...skill.needs.groups.filter(group => !skill.needs.tools[group]?.some(has)),
    ...skill.needs.mcp
      .filter(server => !role.mcp.includes(server) || serversOff.includes(server))
      .map(server => `MCP server ${server}`),
  ]
}

/**
 * Why a skill is not given to a role's agents, in the words the server keeps on the agent (skills.py `split`);
 * null: it can be.
 * shortcut: a model that makes no tool calls is said on the spawn card only (the role's model is known when its agent
 * starts); say it here too if a role is seen with such a model of its own.
 */
export function cannotRun(
  skill: Skill,
  role: Pick<Role, 'tools' | 'mcp'>,
  off: string[],
  serversOff: string[] = [],
): string | null {
  if (!skill.enabled) return 'off on the Tools page'
  const missing = lacking(skill, role, off, serversOff)
  return missing.length > 0 ? `no ${missing.join(', no ')}` : null
}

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
/** How its agents were given the skill: read by them, whole in their brief - or given and never read. */
const givenSaid = (row: SkillRecordRow) =>
  [
    row.used && `read in ${row.used} of ${row.agents}`,
    row.in_brief && `given in full in its brief in ${row.in_brief} of ${row.agents}`,
  ]
    .filter(Boolean)
    .join(' · ') || 'given, not read'

/** How the models did with a skill, a bar a row - jobs taken in, middle cost or steps - from five jobs on; data, no judgment. */
export function SkillBars({ rows }: { rows: SkillRecordRow[] }) {
  const [measure, setMeasure] = useState<Measure>('Taken in')
  if (rows.length === 0) return <p className="muted provider-note">No agent had it in the last 30 days.</p>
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
          // Given and never read (nor given whole in the brief, R190): greyer - its numbers say little of the skill.
          <div key={where} className={`skill-bar${row.used || row.in_brief ? '' : ' skill-bar-given'}`}>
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
            <span className="muted">{givenSaid(row)}</span>
          </div>
        )
      })}
      <p className="muted provider-note">30 days · Data, not an instruction.</p>
    </div>
  )
}
