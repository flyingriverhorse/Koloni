import { useEffect, useLayoutEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { Skill, SkillPreview, SkillRecordRow, SkillSource } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { openInView } from './inView'
import { AddSkill } from './AddSkill'
import { ReadySkills } from './ReadySkills'
import { Shelf } from './Shelf'
import { SkillPanel } from './SkillPanel'

/** What the Tools page's part for skills is asked to do; each throws ApiError. */
export interface SkillActions {
  onPreviewSkill: (source: SkillSource) => Promise<SkillPreview>
  /** `replace`: in place of the one of its name. */
  onAddSkill: (source: SkillSource, scriptsRunUnasked: boolean, sha256: string, replace: boolean) => Promise<Skill>
  onSkillLeave: (skillId: string, scriptsRunUnasked: boolean) => Promise<void>
  onSkillOn: (skillId: string, on: boolean) => Promise<void>
  onDeleteSkill: (skillId: string) => Promise<void>
  onSkillRecord: () => Promise<SkillRecordRow[]>
}

interface Props extends SkillActions {
  skills: Skill[]
  /** What is typed in the search over the page. */
  wanted?: string
  adding: boolean
  onAdding: (open: boolean) => void
}

/** What a skill is, in sight; the rest of it behind ⓘ. */
const lead = (
  <p className="muted provider-note tools-lead">
    A skill is a folder of instructions for one kind of work. KOLONİ keeps a copy no agent writes.{' '}
    <Hint doc={GUIDE.skills}>
      Every agent is told the name and the line of each skill that is on, and reads the whole of one when its work is of
      that kind. A bee on a jar is a role that read it in the last 30 days. Turn off what you do not want.
    </Hint>
  </p>
)

/** The Skills tab, KOLONİ's own store: the shelf of the skills kept, the panel of the one open, and what else there is to add. */
export function SkillsSection({ skills, wanted = '', adding, onAdding, ...actions }: Props) {
  const [open, setOpen] = useState<string | null>(null)
  // The record's rows: null until read, a text where it could not be.
  const [rows, setRows] = useState<SkillRecordRow[] | string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [fresh, setFresh] = useState<string | null>(null)
  const { onSkillRecord } = actions
  useEffect(() => {
    let latest = true
    onSkillRecord().then(
      read => latest && setRows(read),
      err => latest && setRows(errorText(err)),
    )
    return () => {
      latest = false
    }
  }, [onSkillRecord])
  const shown = skills.find(skill => skill.name === open)
  const shownId = shown?.id
  // The jar opened - pressed, or just added - is in sight.
  useLayoutEffect(() => {
    if (shownId) openInView(`tools-skill-${shownId}`)
  }, [shownId])
  const act = (action: Promise<unknown>) => {
    setError(null)
    return action.catch(err => setError(errorText(err)))
  }
  async function add(source: SkillSource, unasked: boolean, sha256: string, replace: boolean) {
    const made = await actions.onAddSkill(source, unasked, sha256, replace)
    onAdding(false)
    setOpen(made.name)
    setFresh(made.id)
  }
  async function remove(skill: Skill) {
    setError(null)
    try {
      await actions.onDeleteSkill(skill.id)
    } catch (err) {
      return setError(errorText(err))
    }
    // The panel is gone with it: the focus goes to the jar beside, or to the button that adds one.
    const at = skills.indexOf(skill)
    const next = skills[at + 1] ?? skills[at - 1]
    setOpen(null)
    document.getElementById(next ? `tools-skill-${next.id}` : 'tools-add')?.focus()
  }
  return (
    <>
      {adding && (
        <AddSkill onPreview={actions.onPreviewSkill} kept={skills} onCancel={() => onAdding(false)} onAdd={add} />
      )}
      <Shelf
        skills={skills}
        rows={rows}
        open={open}
        fresh={fresh}
        onSettled={() => setFresh(null)}
        onOpen={name => setOpen(name === open ? null : name)}
      />
      {shown && (
        <SkillPanel
          key={shown.id}
          skill={shown}
          rows={rows}
          onSwitch={() => void act(actions.onSkillOn(shown.id, !shown.enabled))}
          onRemove={() => void remove(shown)}
          onLeave={on => void act(actions.onSkillLeave(shown.id, on))}
        />
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <ReadySkills
        skills={skills}
        wanted={wanted}
        lead={lead}
        onPreview={actions.onPreviewSkill}
        onAdd={add}
        onShow={setOpen}
      />
    </>
  )
}
