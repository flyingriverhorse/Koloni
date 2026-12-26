import { CaretDown } from '@phosphor-icons/react'
import { useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { RoleChange } from '../agents/RolePanel'
import { LEAVE_NOTE, Licence, SkillBody } from '../agents/SkillApproval'
import { cannotRun, lacking, SkillBars } from '../agents/SkillWindow'
import type { Role, Skill, SkillRecordRow } from '../api/types'
import { useConfirm } from '../shell/Confirm'
import { Bee } from './Flower'
import { count } from './paste'
import { fromOf, lately } from './skillList'

interface Props {
  skill: Skill
  roles: Role[]
  /** KOLONİ's own tools and the MCP servers switched off: a skill that asks for one cannot run. */
  off: string[]
  serversOff?: string[]
  /** The record's rows; null while not read, a text where it could not be. */
  rows: SkillRecordRow[] | string | null
  /** The role it was to be taught as it was added, and why it was not. */
  untaught: { role: string; why: string } | null
  onSwitch: () => void
  onRemove: () => void
  onLeave: (on: boolean) => void
  /** Gives or takes it, or a group of tools it asks for, on a role. */
  onPatchRole?: (role: Role, change: RoleChange) => void
}

/** The panel under the shelf for the jar that is open: what it is for, its text, who knows it, its scripts, how it did. */
export function SkillPanel({ skill, roles, off, serversOff, rows, untaught, onPatchRole, ...on }: Props) {
  const confirm = useConfirm()
  const [reading, setReading] = useState(false)
  const own = Array.isArray(rows) ? rows.filter(row => row.skill === skill.name) : rows
  return (
    <section id={`tools-skill-box-${skill.id}`} className="open-panel" aria-labelledby={`tools-skill-name-${skill.id}`}>
      <div className="open-panel-head">
        <div>
          <h3 id={`tools-skill-name-${skill.id}`}>{skill.description || 'It says nothing of itself.'}</h3>
          <p className="muted skill-from">
            <span className="mono">{skill.name}</span>, {fromOf(skill.source)}. {Array.isArray(own) && lately(own)}
          </p>
        </div>
        <div className="open-panel-acts">
          <button type="button" className="btn" aria-expanded={reading} onClick={() => setReading(!reading)}>
            {reading ? 'Close it' : 'Read it'}
          </button>
          <button type="button" className="btn" onClick={on.onSwitch}>
            {skill.enabled ? 'Turn off' : 'Turn on'}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() =>
              confirm.ask(
                `Remove the skill ${skill.name}? Every role that has it loses it, and KOLONİ’s copy of it is removed. It cannot be undone.`,
                'Remove it',
                on.onRemove,
                'Keep it',
              )
            }
          >
            Remove
          </button>
        </div>
      </div>
      {confirm.shown()}
      {untaught && (
        <div role="alert" className="alert">
          It is on the shelf, but the {untaught.role} was not taught it: {untaught.why}
        </div>
      )}
      {!skill.enabled && (
        <p className="muted provider-note">It is turned off: no agent is given it. Who knows it stays as it is.</p>
      )}
      {reading && (
        <div className="skill-read" role="group" aria-label={`What ${skill.name} says`}>
          <p className="muted mono">
            {skill.version && `v${skill.version} · `}from {skill.source} · <Licence skill={skill} />
          </p>
          <SkillBody skill={skill} />
        </div>
      )}
      <WhoKnows skill={skill} roles={roles} off={off} serversOff={serversOff} onPatchRole={onPatchRole} />
      <Asks skill={skill} />
      <Scripts skill={skill} onLeave={on.onLeave} />
      <HowItDid own={own} />
    </section>
  )
}

/** How the agents that had it did: its rows of the record, a text where that could not be read. */
function HowItDid({ own }: { own: Props['rows'] }) {
  const [record, setRecord] = useState(false)
  return (
    <div>
      <button type="button" className="link-btn server-fold" aria-expanded={record} onClick={() => setRecord(!record)}>
        How it did <CaretDown size={12} aria-hidden />
      </button>
      {record &&
        (typeof own === 'string' ? (
          <p className="muted provider-note">The record could not be read: {own}</p>
        ) : (
          own && <SkillBars rows={own} />
        ))}
    </div>
  )
}

/** Who knows it, each role a switch: those that have it, and the rest when they are asked for. */
function WhoKnows({
  skill,
  roles,
  off,
  serversOff,
  onPatchRole,
}: Pick<Props, 'skill' | 'roles' | 'off' | 'serversOff' | 'onPatchRole'>) {
  const has = (role: Role) => role.skills.includes(skill.name)
  // Those that had it as this was opened stay in their place when it is taken from them.
  const [first] = useState(() => roles.filter(has).map(role => role.id))
  const [all, setAll] = useState(first.length === 0)
  const some = roles.filter(role => has(role) || first.includes(role.id))
  return (
    <div className="open-panel-part" role="group" aria-labelledby={`skill-who-${skill.id}`}>
      <h4 id={`skill-who-${skill.id}`}>Who knows this</h4>
      <div className="skill-who">
        {(all ? roles : some).map(role => {
          const not = cannotRun(skill, role, off, serversOff)
          const missing = skill.enabled ? lacking(skill, role, off, serversOff) : []
          return (
            <span key={role.id} className="skill-role">
              <button
                type="button"
                className="skill-pill"
                aria-pressed={has(role)}
                // One that cannot run it is not given it, and says why; it can be taken from one that has it.
                disabled={!onPatchRole || (!!not && !has(role))}
                onClick={() =>
                  onPatchRole?.(role, {
                    skills: has(role) ? role.skills.filter(name => name !== skill.name) : [...role.skills, skill.name],
                  })
                }
              >
                <Bee /> {titleOf(role.name)} {not && skill.enabled && <span className="skill-not">({not})</span>}
              </button>
              {onPatchRole &&
                skill.needs.groups
                  .filter(group => missing.includes(group))
                  .map(group => (
                    <button
                      key={group}
                      type="button"
                      className="btn btn-small"
                      onClick={() =>
                        onPatchRole(role, {
                          tools: [
                            ...role.tools,
                            ...skill.needs.tools[group].filter(tool => !role.tools.includes(tool)),
                          ],
                        })
                      }
                    >
                      Give {titleOf(role.name)} {group}
                    </button>
                  ))}
            </span>
          )
        })}
        {some.length > 0 && some.length < roles.length && (
          <button type="button" className="link-btn server-fold" aria-expanded={all} onClick={() => setAll(!all)}>
            Teach it to others <CaretDown size={12} aria-hidden />
          </button>
        )}
      </div>
    </div>
  )
}

/** The tools it asks for. With no allowed-tools nothing is said: it may run anywhere, or not - its record shows. */
function Asks({ skill: { needs } }: { skill: Skill }) {
  const asked = [...needs.groups, ...needs.mcp.map(server => `MCP server ${server}`)]
  if (asked.length + needs.unknown.length === 0) return null
  return (
    <p className="open-panel-part chips">
      It asks for
      {asked.map(one => (
        <span key={one} className="chip">
          {one}
        </span>
      ))}
      {needs.unknown.map(one => (
        <span key={one} className="chip mono" title="Not one of KOLONİ’s tools: it keeps the skill from no role">
          {one} (unknown)
        </span>
      ))}
    </p>
  )
}

/** Whether its scripts run without asking: the user's word, given as it was added. */
function Scripts({ skill, onLeave }: { skill: Skill; onLeave: (on: boolean) => void }) {
  if (skill.scripts.length === 0) return null
  const id = `skill-leave-${skill.id}`
  const choice = (free: boolean, words: string) => (
    <label className="choice">
      <input
        type="radio"
        name={id}
        checked={skill.scripts_run_unasked === free}
        aria-describedby={`${id}-note`}
        onChange={() => onLeave(free)}
      />
      <span>{words}</span>
    </label>
  )
  return (
    <fieldset className="open-panel-part skill-scripts">
      <legend>
        It brings {count(skill.scripts.length, 'small program')}:{' '}
        <span className="mono">{skill.scripts.join(', ')}</span>
      </legend>
      {choice(true, 'Run without asking')}
      {choice(false, 'A second model looks at each run first')}
      <p id={`${id}-note`} className="muted provider-note">
        {LEAVE_NOTE}
      </p>
    </fieldset>
  )
}
