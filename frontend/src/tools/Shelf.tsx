import type { CSSProperties } from 'react'
import type { Skill, SkillRecordRow } from '../api/types'
import { GLASS, GlassJar } from '../shell/GlassJar'
import { Bee } from './Flower'
import { honeyOf, readable, readersOf } from './skillList'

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

/** A long word may part in its middle, with a hyphen (a soft one): not before its last letter. */
const parting = (name: string) =>
  name.replace(/\w{12,}/g, word => `${word.slice(0, word.length / 2)}\u00AD${word.slice(word.length / 2)}`)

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
  /** The record's rows; null while not read, a text where it could not be. */
  rows: SkillRecordRow[] | string | null
  /** The name of the one whose panel is open. */
  open: string | null
  /** The skill's id, added a moment ago: its honey is poured. */
  fresh: string | null
  /** Poured: not again each time the tab is shown. */
  onSettled: () => void
  onOpen: (name: string) => void
}

/** The shelf: each skill a jar, a button that opens its panel; a bee on it for each role that read it lately. */
export function Shelf({ skills, rows, open, fresh, onSettled, onOpen }: Props) {
  // Two names, or one and how many more; nothing while the record is not known.
  const edge = (readers: string[]) =>
    readers.length > 2
      ? `${readers[0]} and ${readers.length - 1} more`
      : readers.join(', ') || (Array.isArray(rows) ? 'Not read lately' : '')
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
        const own = Array.isArray(rows) && skill.enabled ? rows.filter(row => row.skill === skill.name) : []
        const readers = readersOf(own).map(([role]) => role)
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
              <GlassJar
                className="jar-drawn"
                viewBox="0 0 130 172"
                honey={
                  skill.enabled && (
                    <g className={fresh === skill.id ? 'jar-poured' : undefined}>
                      <path
                        style={{ fill: honeyOf(skill.name) } as CSSProperties}
                        d="M15 65Q40 58 65 66T115 64V148Q115 161 102 161H28Q15 161 15 148Z"
                      />
                      <path className="jar-shine" d="M15 65Q40 58 65 66T115 64V73Q90 78 65 73T15 74Z" />
                    </g>
                  )
                }
              >
                {readers.slice(0, SEATS.length).map((role, at) => (
                  <g key={role} transform={`translate(${SEATS[at].join(' ')})`}>
                    <Bee />
                  </g>
                ))}
              </GlassJar>
              <span className="jar-label">
                <span>{parting(readable(skill.name))}</span>
              </span>{' '}
              <span className="jar-edge">
                <span>{skill.enabled ? edge(readers) : 'Turned off'}</span>
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
