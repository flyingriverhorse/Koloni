import { X } from '@phosphor-icons/react'
import { type FormEvent, useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { Project } from '../api/types'
import { DeleteProject } from './DeleteProject'
import { FolderNotes } from './FolderNotes'
import { DraftsProvider, Modal, useClosing, useDrafts } from './Modal'
import { type ProjectSettingsValues, savedSaid } from './ProjectSettings'
import { Rules } from './sections/Asked'
import { useTestsAndGit } from './sections/Checks'
import { useProjectCommands } from './sections/Commands'
import { useContinueSteps } from './sections/Limits'
import { useMemoryLinks } from './sections/MemoryWeb'
import { useNewChats } from './sections/NewChats'
import { Legend, SaveBar } from './sections/part'
import { folderSaid } from './sections/said'
import { changes } from './sections/usual'

/**
 * Where a link or Ctrl+K may open the Project page, and the group each brings into sight (null: the top). Named, where
 * they can be, as the places were in Settings' This project before 0.1.11, so that a link to one lands where it is
 * now; `memory-links` is the Memory page's "Also look in…", `run-on` Commands and secrets' part that moved here,
 * `project-limits` the Limits group (Continue's steps), which the step limit's note in Settings links to.
 */
const PLACES = {
  project: null,
  'run-on': 'project-commands',
  'new-chats': 'project-new-chats',
  'memory-links': 'project-memory',
  'project-limits': 'project-limits',
  rules: 'project-rules',
} as const satisfies Record<string, string | null>

/** A place of the Project page a link or Ctrl+K may ask for. */
export type PagePlace = keyof typeof PLACES
export const isPagePlace = (place: string): place is PagePlace => Object.hasOwn(PLACES, place)

/** Ctrl+K's: the page - also by This folder, its name in Settings' This project before - and what moved onto it, by
 *  its name before (Continue's steps by their own). */
export const PAGE_PLACES: { place: PagePlace; name: string; also?: string[] }[] = [
  { place: 'project', name: 'Project', also: ['This folder'] },
  { place: 'run-on', name: 'Project › Commands and secrets' },
  { place: 'new-chats', name: 'Project › New chats start with' },
  { place: 'project-limits', name: 'Project › Limits', also: ['Continue gives this many more steps'] },
  { place: 'rules', name: 'Project › Runs without asking' },
]

interface Props {
  project: Project
  dockerAvailable: boolean
  dockerError: string | null
  /** The shell commands on this machine run in (/health); not given or null until known. */
  shell?: string | null
  /** Why a PowerShell 7 that is there is not used (/health.shell_note); null when it is, or there is none. */
  shellNote?: string | null
  onSave: (values: ProjectSettingsValues) => Promise<void>
  /** The user's yes to what the folder's .koloni/settings.json asks for, as the card showed it; the project as it is then saved. */
  onUseKoloni?: (asks: Project['koloni']['asks']) => Promise<Project>
  /** The open chat of this project: listed under Runs without asking even with none. */
  chat?: { id: string; title: string }
  /** A place asked for, each time with a new count. */
  asked?: { place: PagePlace; n: number }
  /** Kept, but Settings shown in its place (a link in it went there): what is typed stays. */
  hidden?: boolean
  onClose: () => void
}

/**
 * The Project page (0.1.11, "Settings in one place" slice 1): what truly belongs to one project, in one column, in a
 * window over the chat (⚙ beside the folder button, the Chats page, Ctrl+K) - where its commands run and the secrets they see, its map, tests and git, what a new chat
 * of it starts with, whose memory recall also looks in, the steps Continue gives, what runs without asking, its
 * folder's rules, and Delete project. One Save sends what changed, as `PATCH /api/projects/{id}` did from Settings' This project.
 */
export function ProjectPage({
  project,
  dockerAvailable,
  dockerError,
  shell,
  shellNote,
  onSave,
  onUseKoloni,
  chat,
  asked,
  hidden,
  onClose,
}: Props) {
  const commands = useProjectCommands(project, { dockerAvailable, dockerError, shell, shellNote })
  const tests = useTestsAndGit(project)
  const chats = useNewChats(project)
  const memory = useMemoryLinks(project)
  const limits = useContinueSteps(project)
  const groups = [commands, tests, chats, memory, limits]
  const patch: ProjectSettingsValues = Object.assign({}, ...groups.map(group => group.patch))
  const changed = groups.some(group => group.changed)
  const valid = groups.every(group => group.valid)
  // (A server older than the page has no .koloni/ to say anything of.)
  const koloni = project.koloni as Project['koloni'] | undefined
  const saving = useSaving(koloni, onSave)
  const title = useBrought(asked)
  // Closed by its ✕, Esc or a click beside it: what is changed and not saved - its Save's, or typed in a form with a
  // button of its own (a part's test command, a site) - is not thrown away without asking.
  const drafts = useDrafts()
  const { dismiss, question } = useClosing(changed || drafts.typed, onClose)

  async function submit(event: FormEvent) {
    event.preventDefault()
    // (Nothing changed, or a value that cannot be sent: an Enter in a field sends nothing.)
    if (changed && valid) await saving.save(patch)
  }

  return (
    <Modal labelledBy="project-page-title" className="settings-page project-page" hidden={hidden} onDismiss={dismiss}>
      <div className="settings-head">
        <h2 id="project-page-title" ref={title} tabIndex={-1}>
          Project · {project.name}
        </h2>
        <span className="muted mono settings-order">{project.root_path}</span>
        <button type="button" className="icon-btn" aria-label="Close the project page" onClick={dismiss}>
          <X size={14} />
        </button>
      </div>
      {question}
      <DraftsProvider value={drafts.report}>
        <div className="project-page-body">
          <form className="role-editor project-page-form" aria-label="Project page" onSubmit={submit}>
            <p className="set-said">{folderSaid(koloni)}</p>
            <FolderNotes
              project={project}
              koloni={koloni}
              onUseKoloni={onUseKoloni}
              take={now => commands.take?.(now)}
            />
            <h3 id="project-commands">Commands</h3>
            {commands.view}
            <h3>Tests and git</h3>
            {tests.view}
            <h3 id="project-new-chats">New chats here start with</h3>
            {chats.view}
            <h3 id="project-memory">Memory</h3>
            {memory.view}
            <h3 id="project-limits">Limits</h3>
            {limits.view}
            <h3 id="project-rules">Runs without asking</h3>
            <Rules projectId={project.id} chat={chat} asked={asked?.place === 'rules' ? asked.n : undefined} />
            <FolderRules rules={koloni?.rules} />
            <Legend />
            {saving.error && (
              <div role="alert" className="alert">
                {saving.error}
              </div>
            )}
            <SaveBar
              changed={changed}
              valid={valid}
              busy={saving.busy}
              said={changes(project, patch)}
              saved={savedSaid(saving.saved && !changed, saving.keptBefore, koloni)}
            />
          </form>
          <DeleteProject project={project} />
        </div>
      </DraftsProvider>
    </Modal>
  )
}

/** The page's one Save: busy while it goes, why it was refused, and whether it was the save that put the settings into
 *  the folder's .koloni/ (said once). */
function useSaving(koloni: Project['koloni'] | undefined, onSave: Props['onSave']) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  // Whether .koloni/settings.json was there before the last save: the save that put it there says so, once.
  const [keptBefore, setKeptBefore] = useState(true)
  async function save(patch: ProjectSettingsValues) {
    setBusy(true)
    setError(null)
    setSaved(false)
    setKeptBefore(koloni?.settings_kept ?? true)
    try {
      await onSave(patch)
      setSaved(true)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, saved, keptBefore, save }
}

/** A place asked for, each time with a new count: its group brought into sight - and, where the focus was lost with
 *  what asked, the page's title takes it. */
function useBrought(asked: Props['asked']) {
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    const at = document.activeElement
    if (!at || at === document.body || at.closest('[hidden]')) title.current?.focus({ preventScroll: true })
    const id = asked && PLACES[asked.place]
    // (jsdom has no scrollIntoView.)
    if (id) document.getElementById(id)?.scrollIntoView?.({ block: 'start' })
  }, [asked])
  return title
}

/** The folder's .koloni/rules.md, read only: content, not a setting. */
function FolderRules({ rules }: { rules: string | null | undefined }) {
  if (!rules) return null
  return (
    <section aria-label="This folder’s rules" className="field">
      <h3>This folder’s rules</h3>
      <span className="choice-note">
        From .koloni/rules.md, kept in git: every agent working here is given them. You change them on the Memory page.
      </span>
      <div className="memory-lines">
        <pre>{rules}</pre>
      </div>
    </section>
  )
}
