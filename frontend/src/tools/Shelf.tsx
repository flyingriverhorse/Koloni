import { Warning } from '@phosphor-icons/react'
import type { CSSProperties } from 'react'
import type { Role, Skill } from '../api/types'
import { cannotRun } from '../agents/SkillWindow'
import { Bee } from './Flower'
import { honeyOf, namesOf, readable } from './skillList'

const GLASS = 'M27 42Q14 48 14 64V148Q14 162 28 162H102Q116 162 116 148V64Q116 48 103 42Z'
/** Where the bees sit, in turn; more than these are said in words. */
const SEATS = [
  [20, 10],
  [84, -2],
  [50, -14],
  [-4, 36],
  [108, 40],
  [62, 12],
]
/** More than this, and the jars stand smaller, in rows. */
const FEW = 6

/** A jar for a skill that is ready to add. */
export function SmallJar({ name }: { name: string }) {
  return (
    <svg viewBox="0 16 130 150" aria-hidden="true">
      <path d={GLASS} fill={honeyOf(name)} />
      <rect className="jar-lid" x="23" y="20" width="84" height="20" rx="6" />
      <rect className="jar-paper" x="30" y="88" width="70" height="38" rx="5" />
    </svg>
  )
}

interface Props {
  skills: Skill[]
  roles: Role[]
  off: string[]
  serversOff?: string[]
  /** The name of the one whose panel is open. */
  open: string | null
  /** The skill's id, added a moment ago: its honey is poured. */
  fresh: string | null
  /** The role's id, given the open one a moment ago: its bee comes. */
  guest: string | null
  /** The one added a moment ago that its role could not be taught. */
  untaught: { id: string; role: string } | null
  /** Poured, or landed: not again each time the tab is shown. */
  onSettled: () => void
  onOpen: (name: string) => void
}

/** The shelf: each skill a jar, a button that opens its panel; a bee on it for each role that can use it. */
export function Shelf({ skills, roles, off, serversOff, open, fresh, guest, untaught, onSettled, onOpen }: Props) {
  if (skills.length === 0)
    return (
      <div className="shelf">
        <div className="shelf-none">
          <b>The shelf is empty</b>
          <span>A skill teaches your agents one kind of work. Take one below.</span>
        </div>
      </div>
    )
  return (
    <ul className={`shelf${skills.length > FEW ? ' shelf-many' : ''}`} aria-label="Skills">
      {skills.map(skill => {
        const given = roles.filter(role => role.skills.includes(skill.name))
        const kept = skill.enabled ? given.filter(role => cannotRun(skill, role, off, serversOff)) : []
        const bees = skill.enabled ? given.filter(role => !kept.includes(role)) : []
        const shown = open === skill.name
        return (
          <li key={skill.id}>
            <button
              id={`tools-skill-${skill.id}`}
              type="button"
              className="jar"
              aria-expanded={shown}
              aria-controls={shown ? `tools-skill-box-${skill.id}` : undefined}
              onClick={() => onOpen(skill.name)}
              onAnimationEnd={onSettled}
            >
              <svg className="jar-drawn" viewBox="0 0 130 172" aria-hidden="true">
                <path className="jar-glass" d={GLASS} />
                {skill.enabled && (
                  <g className={fresh === skill.id ? 'jar-poured' : undefined}>
                    <path
                      style={{ fill: honeyOf(skill.name) } as CSSProperties}
                      d="M15 65Q40 58 65 66T115 64V148Q115 161 102 161H28Q15 161 15 148Z"
                    />
                    <path className="jar-shine" d="M15 65Q40 58 65 66T115 64V73Q90 78 65 73T15 74Z" />
                  </g>
                )}
                <path className="jar-gleam" d="M24 62V142" />
                <path className="jar-rim" d={GLASS} />
                <g className="jar-top">
                  <rect className="jar-lid" x="23" y="26" width="84" height="17" rx="5" />
                  <path className="jar-lid-shine" d="M28 31H102" />
                </g>
                {bees.slice(0, SEATS.length).map((role, at) => (
                  <g key={role.id} transform={`translate(${SEATS[at].join(' ')})`}>
                    <g className={shown && guest === role.id ? 'jar-guest' : undefined}>
                      <Bee />
                    </g>
                  </g>
                ))}
              </svg>
              <span className="jar-label">
                <span>{readable(skill.name)}</span>
              </span>{' '}
              <span className="jar-edge">
                <span>
                  {untaught?.id === skill.id ? (
                    <>
                      <Warning size={12} weight="fill" aria-hidden /> Not taught to the {untaught.role}
                    </>
                  ) : kept.length > 0 ? (
                    <>
                      <Warning size={12} weight="fill" aria-hidden /> {namesOf(kept)} can’t use it yet
                    </>
                  ) : !skill.enabled ? (
                    'Turned off'
                  ) : (
                    namesOf(bees) || 'No one knows it yet'
                  )}
                </span>
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
