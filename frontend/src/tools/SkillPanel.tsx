import { CaretDown } from '@phosphor-icons/react'
import { useState } from 'react'
import { LEAVE_NOTE, Licence, SkillBody } from '../agents/SkillApproval'
import { SkillBars } from '../agents/SkillWindow'
import type { Skill, SkillRecordRow } from '../api/types'
import { useConfirm } from '../shell/Confirm'
import { count } from './paste'
import { fromOf, lately } from './skillList'

interface Props {
  skill: Skill
  /** The record's rows; null while not read, a text where it could not be. */
  rows: SkillRecordRow[] | string | null
  onSwitch: () => void
  onRemove: () => void
  onLeave: (on: boolean) => void
}

/** The panel under the shelf for the jar that is open: what it is for, who read it, its text, its scripts, how it did. */
export function SkillPanel({ skill, rows, ...on }: Props) {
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
                `Remove the skill ${skill.name}? No agent sees it any more, and KOLONİ’s copy of it is removed. It cannot be undone.`,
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
      {!skill.enabled && <p className="muted provider-note">It is turned off: no agent sees it.</p>}
      {reading && (
        <div className="skill-read" role="group" aria-label={`What ${skill.name} says`}>
          <p className="muted mono">
            {skill.version && `v${skill.version} · `}from {skill.source} · <Licence skill={skill} />
          </p>
          <SkillBody skill={skill} />
        </div>
      )}
      <Asks skill={skill} />
      <Scripts skill={skill} onLeave={on.onLeave} />
      <HowItDid own={own} />
    </section>
  )
}

/** How the agents that read it did: its rows of the record, a text where that could not be read. */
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
        <span key={one} className="chip mono" title="Not one of KOLONİ’s tools: it keeps the skill from no agent">
          {one} (unknown)
        </span>
      ))}
      {asked.length > 0 && <span className="muted">An agent without them is not given it.</span>}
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
