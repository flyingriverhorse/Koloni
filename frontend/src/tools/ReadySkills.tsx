import { type ReactNode, useState } from 'react'
import { flushSync } from 'react-dom'
import { titleOf } from '../agents/agentStatus'
import { errorText } from '../api/client'
import type { Role, Skill, SkillPreview, SkillSource } from '../api/types'
import { SkillToAdd } from './AddSkill'
import { SmallJar } from './Shelf'
import { addressOf, keptNamed, READY_SKILLS, readable, type ReadySkill } from './skillList'
import { WhatElse } from './WhatElse'

const saysWord = (ready: ReadySkill, wanted: string) =>
  `${ready.want}\n${readable(ready.name)}\n${ready.name}\n${titleOf(ready.role)}`.toLowerCase().includes(wanted)

/**
 * The ready skills not on the shelf yet, each by what it does for you. One is read from GitHub and shown, as any skill
 * is - its text, licence and scripts, the other files by name -, before it is added and taught to its role.
 */
export function ReadySkills({
  skills,
  roles,
  wanted,
  lead,
  onPreview,
  onTeach,
  onShow,
}: {
  skills: Skill[]
  roles: Role[]
  /** What is typed in the search over the page. */
  wanted: string
  lead: ReactNode
  onPreview: (source: SkillSource) => Promise<SkillPreview>
  /** Adds it and gives it to the role, where there is one. */
  onTeach: (source: SkillSource, unasked: boolean, sha256: string, replace: boolean, role?: Role) => Promise<void>
  /** Opens one that is on the shelf already. */
  onShow: (name: string) => void
}) {
  const [busy, setBusy] = useState<string | null>(null)
  const [looked, setLooked] = useState<{ name: string; skill: SkillPreview } | null>(null)
  const [failed, setFailed] = useState<{ name: string; why: string } | null>(null)
  const found = READY_SKILLS.filter(ready => saysWord(ready, wanted))
  // On the shelf already: one of these, or your own by its name or its line.
  const have = skills.filter(
    skill =>
      wanted &&
      (`${skill.name}\n${readable(skill.name)}\n${skill.description}`.toLowerCase().includes(wanted) ||
        found.some(ready => keptNamed([skill], ready.name))),
  )

  async function act(name: string, action: () => Promise<void>) {
    setBusy(name)
    setFailed(null)
    try {
      await action()
    } catch (err) {
      setFailed({ name, why: errorText(err) })
    } finally {
      setBusy(null)
    }
  }
  const under = (ready: ReadySkill) => {
    const role = roles.find(one => one.name === ready.role)
    return (
      <>
        {looked?.name === ready.name && (
          <SkillToAdd
            id={`ready-${ready.name}`}
            skill={looked.skill}
            kept={skills}
            busy={busy !== null}
            add={role ? `Teach it to the ${titleOf(role.name)}` : 'Add skill'}
            onAdd={(unasked, replace) =>
              void act(ready.name, async () => {
                // (By the commit it was read at.)
                await onTeach({ github: looked.skill.source }, unasked, looked.skill.sha256, replace, role)
                setLooked(null)
              })
            }
            onCancel={() => {
              flushSync(() => setLooked(null))
              document.getElementById(`ready-add-${ready.name}`)?.focus()
            }}
          />
        )}
        {failed?.name === ready.name && (
          <div role="alert" className="alert">
            {readable(ready.name)} was not added: {failed.why}
          </div>
        )}
      </>
    )
  }
  return (
    <WhatElse
      id="ready-skills"
      title="What else should they know how to do?"
      lead={lead}
      have={
        have.length > 0 && (
          <>
            <b>They know it already</b>
            {have.map(skill => (
              <button key={skill.id} type="button" className="btn" onClick={() => onShow(skill.name)}>
                Show {readable(skill.name)}
              </button>
            ))}
          </>
        )
      }
      offers={found
        .filter(ready => !keptNamed(skills, ready.name))
        .map(ready => ({
          key: ready.name,
          mark: <SmallJar name={ready.name} />,
          want: ready.want,
          line: `${readable(ready.name)}. Good for the ${titleOf(ready.role)}`,
          action:
            looked?.name === ready.name ? null : (
              <button
                id={`ready-add-${ready.name}`}
                type="button"
                className="btn"
                aria-label={busy === ready.name ? undefined : `Add ${readable(ready.name)}`}
                disabled={busy !== null}
                onClick={() =>
                  void act(ready.name, async () =>
                    setLooked({ name: ready.name, skill: await onPreview({ github: addressOf(ready) }) }),
                  )
                }
              >
                {busy === ready.name ? 'Reading it…' : 'Add'}
              </button>
            ),
          under: looked?.name === ready.name || failed?.name === ready.name ? under(ready) : undefined,
        }))}
      none={
        <>
          <b>{wanted ? 'None of these does that' : 'You have taken them all'}</b>
          <span className="muted">Add your own with the button at the top: a GitHub address, a folder or a .zip.</span>
        </>
      }
    />
  )
}
