import { useEffect, useLayoutEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { Role, Skill, SkillPreview, SkillRecordRow, SkillSource } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import type { RoleChange } from '../agents/RolePanel'
import { cannotRun } from '../agents/SkillWindow'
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
  /** `replace`: in place of the one of its name (the roles that have it keep it). */
  onAddSkill: (source: SkillSource, scriptsRunUnasked: boolean, sha256: string, replace: boolean) => Promise<Skill>
  onSkillLeave: (skillId: string, scriptsRunUnasked: boolean) => Promise<void>
  onSkillOn: (skillId: string, on: boolean) => Promise<void>
  onDeleteSkill: (skillId: string) => Promise<void>
  onSkillRecord: () => Promise<SkillRecordRow[]>
  /** A skill given to a role or taken from it, or a group of tools it asks for given (0.1.0-ui: here, not on the role). `seen`:
   *  the `updated_at` of the role the change was built on. */
  onPatchRole?: (roleId: string, change: RoleChange, seen: string) => Promise<void>
}

interface Props extends SkillActions {
  skills: Skill[]
  roles: Role[]
  /** KOLONİ's own tools switched off on the first tab: a skill that asks for one cannot run. */
  off: string[]
  /** The MCP servers switched off on the Servers tab: a skill that asks for one cannot run. */
  serversOff?: string[]
  /** Asked for from a role ("skills") or a spawn card ("skill:<name>", its jar open). */
  picked?: string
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
      You say here which roles know one; one you turn off is given to no role. Its agents are told each skill’s name and
      line, and read the whole of one when they need it.
    </Hint>
  </p>
)

/** The Skills tab, KOLONİ's own store: the shelf of the skills kept, the panel of the one open, and what else there is to add. */
export function SkillsSection({
  skills,
  roles,
  off,
  serversOff,
  picked,
  wanted = '',
  adding,
  onAdding,
  onPatchRole,
  ...actions
}: Props) {
  const [open, setOpen] = useState<string | null>(picked?.startsWith('skill:') ? picked.slice(6) : null)
  // The record's rows: null until read, a text where it could not be.
  const [rows, setRows] = useState<SkillRecordRow[] | string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [fresh, setFresh] = useState<string | null>(null)
  const [guest, setGuest] = useState<string | null>(null)
  // The skill added a moment ago that its role could not be taught, by its id, and why.
  const [untaught, setUntaught] = useState<{ id: string; role: string; why: string } | null>(null)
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
  // The jar opened - pressed, just added, or picked from a role - is in sight.
  useLayoutEffect(() => {
    if (shownId) openInView(`tools-skill-${shownId}`)
  }, [shownId])
  const act = (action: Promise<unknown>) => {
    setError(null)
    return action.catch(err => setError(errorText(err)))
  }
  const show = (name: string) => {
    setOpen(name)
    setGuest(null)
  }
  const patch = (role: Role, change: RoleChange) => {
    setUntaught(null)
    if (change.skills && change.skills.length > role.skills.length) setGuest(role.id)
    void act(onPatchRole!(role.id, change, role.updated_at))
  }
  async function add(source: SkillSource, unasked: boolean, sha256: string, replace: boolean, role?: Role) {
    const made = await actions.onAddSkill(source, unasked, sha256, replace)
    onAdding(false)
    show(made.name)
    setFresh(made.id)
    setUntaught(null)
    if (!role || !onPatchRole || replace) return
    // (As the panel's own switch of a role: one that cannot run it is not given it.)
    const not = cannotRun(made, role, off, serversOff)
    const why = not ? `it has ${not}` : await taught(role, made)
    if (why) setUntaught({ id: made.id, role: titleOf(role.name), why })
  }
  /** Gives a skill just added to its role; what kept it from that, if anything did. */
  async function taught(role: Role, made: Skill) {
    setGuest(role.id)
    return onPatchRole!(role.id, { skills: [...role.skills, made.name] }, role.updated_at).then(() => null, errorText)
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
        roles={roles}
        off={off}
        serversOff={serversOff}
        open={open}
        fresh={fresh}
        guest={guest}
        untaught={untaught}
        onSettled={() => {
          setFresh(null)
          setGuest(null)
        }}
        onOpen={name => (name === open ? setOpen(null) : show(name))}
      />
      {shown && (
        <SkillPanel
          key={shown.id}
          skill={shown}
          roles={roles}
          off={off}
          serversOff={serversOff}
          rows={rows}
          untaught={untaught?.id === shown.id ? untaught : null}
          onSwitch={() => void act(actions.onSkillOn(shown.id, !shown.enabled))}
          onRemove={() => void remove(shown)}
          onLeave={on => void act(actions.onSkillLeave(shown.id, on))}
          onPatchRole={onPatchRole && patch}
        />
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <ReadySkills
        skills={skills}
        roles={roles}
        wanted={wanted}
        lead={lead}
        onPreview={actions.onPreviewSkill}
        onTeach={add}
        onShow={show}
      />
    </>
  )
}
