import { type ChangeEvent, type KeyboardEvent, useRef, useState } from 'react'
import { ScriptsLeave, SkillShown } from '../agents/SkillApproval'
import { errorText } from '../api/client'
import type { Skill, SkillPreview, SkillSource, SkillUpload } from '../api/types'
import { keptNamed } from './skillList'

/** What a skill may hold (app.extensions.skills.MAX_BYTES): a larger pick is refused here, before it is sent. */
const MAX_SKILL_BYTES = 5 * 1024 * 1024
/** A .zip may be larger (skills.MAX_ZIP_ENCODED): its .git and node_modules are left out unread, the rest held to 5 MiB there. */
const MAX_ZIP_BYTES = 25 * 1024 * 1024
// Not sent: the folders a skill's folder is read without (app.workspace.SKIP_DIRS); the app judges the rest again.
const NOT_SENT = /(^|\/)(\.git|node_modules|\.venv|__pycache__)\//

/** A file's bytes as base64 (a data URL's tail: no string of the whole file is built by hand). */
const base64 = (file: Blob) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).replace(/^[^,]*,/, ''))
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(file)
  })

/** A chosen folder's files (by the path the browser gives each), or a .zip, as the app takes them. */
// shortcut: a browser may follow a link in a chosen folder and send what it leads to (a File cannot tell one); the
// folder's note says so, and a .zip or the folder path keeps links out.
async function uploadOf(files: File[], zip: boolean): Promise<SkillUpload> {
  const sent = zip ? files.slice(0, 1) : files.filter(file => !NOT_SENT.test(file.webkitRelativePath))
  const size = sent.reduce((sum, file) => sum + file.size, 0)
  const mib = (bytes: number) => (bytes / 1024 / 1024).toFixed(1)
  if (zip && size > MAX_ZIP_BYTES) throw new Error(`A skill’s .zip is at most 25 MiB; this is ${mib(size)} MiB.`)
  if (!zip && size > MAX_SKILL_BYTES)
    throw new Error(`A skill holds at most 5 MiB; this is ${mib(size)} MiB. Choose the skill’s own folder.`)
  if (zip) return { zip: await base64(sent[0]) }
  return {
    files: await Promise.all(
      sent.map(async file => ({ path: file.webkitRelativePath || file.name, data: await base64(file) })),
    ),
  }
}

/** A skill read, shown whole before it is kept: its scripts' leave, whether it replaces one, and the yes. */
export function SkillToAdd({
  id,
  skill,
  kept,
  busy,
  add,
  onAdd,
  onCancel,
}: {
  id: string
  skill: SkillPreview
  /** The skills kept already: one of its name is replaced, and said so. */
  kept: Skill[]
  busy: boolean
  /** What the yes says. */
  add: string
  onAdd: (unasked: boolean, replace: boolean) => void
  onCancel?: () => void
}) {
  const [unasked, setUnasked] = useState(true)
  const replacing = !!keptNamed(kept, skill.name)
  return (
    <div className="cmd-approval">
      <SkillShown skill={skill} />
      <ScriptsLeave
        id={`${id}-leave`}
        skill={skill}
        texts={skill.script_texts}
        checked={unasked}
        onChange={setUnasked}
      />
      {replacing && (
        <p id={`${id}-replaces`} className="choice-note">
          A skill named <span className="mono">{skill.name}</span> is kept already: this replaces it, and the roles that
          have it keep it.
        </p>
      )}
      <div className="change-actions">
        <button
          type="button"
          className="btn btn-small btn-primary"
          disabled={busy}
          aria-describedby={replacing ? `${id}-replaces` : undefined}
          onClick={() => onAdd(unasked, replacing)}
        >
          {replacing ? 'Replace skill' : add}
        </button>
        {onCancel && (
          <button type="button" className="btn btn-small" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </div>
  )
}

/** A folder, a .zip or a GitHub repository, read and shown - its scripts whole, its licence, what is not copied - before its skill is kept. */
export function AddSkill({
  onPreview,
  onAdd,
  kept,
  onCancel,
}: {
  onPreview: (source: SkillSource) => Promise<SkillPreview>
  onAdd: (source: SkillSource, unasked: boolean, sha256: string, replace: boolean) => Promise<void>
  /** The skills kept already. */
  kept: Skill[]
  /** Put away (opened from the Add menu at the page's top). */
  onCancel: () => void
}) {
  const [folder, setFolder] = useState('')
  const [github, setGithub] = useState('')
  // What was read, and from where: a repository's by the commit it was read at.
  const [found, setFound] = useState<{ skill: SkillPreview; from: SkillSource } | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function act(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  const read = (source: SkillSource | Promise<SkillSource>) =>
    void act(async () => {
      const from = await source
      const skill = await onPreview(from)
      if (skill) setFound({ skill, from: 'github' in from ? { github: skill.source } : from })
    })
  const folderPick = useRef<HTMLInputElement>(null)
  const zipPick = useRef<HTMLInputElement>(null)
  const upload = (zip: boolean) => (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? [])
    e.target.value = '' // (so the same pick again is read again)
    if (files.length > 0) read(uploadOf(files, zip).then(upload => ({ upload })))
  }
  // (Enter reads: it does not save the role around it.)
  const enter = (source: SkillSource | null) => (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== 'Enter') return
    e.preventDefault()
    if (source) read(source)
  }

  return (
    // (Not a fold: its line, clicked, put the form away - the user's, 6 Nov. Cancel does.)
    <section className="role-editor tools-editor" aria-labelledby="skill-add-title">
      <div id="skill-add-title" className="kicker">
        Add a skill
      </div>
      <div className="field">
        <label htmlFor="skill-folder">Skill folder</label>
        <input
          id="skill-folder"
          // (Shown only when asked for, from the Add menu: what is asked for takes the focus.)
          autoFocus
          className="input mono"
          value={folder}
          placeholder="The full path of a folder with a SKILL.md"
          aria-describedby="skill-folder-note"
          onChange={e => {
            setFolder(e.target.value)
            setFound(null)
          }}
          onKeyDown={enter(folder.trim() ? { folder: folder.trim() } : null)}
        />
        <span id="skill-folder-note" className="choice-note">
          KOLONİ keeps a copy in its own store, which no agent writes, so a later change to the folder does not change
          the skill. Secrets (a .env, a key, a credentials file) and links are not copied. A folder or a .zip chosen
          here is uploaded from this browser (5 MiB at most) and read the same way. But with Choose folder… a browser
          may follow a link and send what it points to: to keep links out, type the folder’s path or upload a .zip.
        </span>
      </div>
      <div className="tools-bar">
        <button
          type="button"
          className="btn btn-small"
          disabled={busy || !folder.trim()}
          onClick={() => read({ folder: folder.trim() })}
        >
          Read the folder
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => folderPick.current?.click()}>
          Choose folder…
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => zipPick.current?.click()}>
          Upload .zip…
        </button>
      </div>
      {/* (webkitdirectory: not in React's types, but every browser's folder picker) */}
      <input
        ref={folderPick}
        type="file"
        hidden
        multiple
        {...{ webkitdirectory: '' }}
        aria-label="A skill's folder to upload"
        onChange={upload(false)}
      />
      <input
        ref={zipPick}
        type="file"
        hidden
        accept=".zip,application/zip"
        aria-label="A skill's .zip to upload"
        onChange={upload(true)}
      />
      <div className="field">
        <label htmlFor="skill-github">From GitHub</label>
        <input
          id="skill-github"
          className="input mono"
          value={github}
          placeholder="https://github.com/owner/repository/tree/main/folder"
          aria-describedby="skill-github-note"
          onChange={e => {
            setGithub(e.target.value)
            setFound(null)
          }}
          onKeyDown={enter(github.trim() ? { github: github.trim() } : null)}
        />
        <span id="skill-github-note" className="choice-note">
          A public repository, or a folder in it. Only its file list, SKILL.md, licence and scripts are read now; the
          rest is downloaded from the same commit when you add it.
        </span>
      </div>
      <div className="tools-bar">
        <button
          type="button"
          className="btn btn-small"
          disabled={busy || !github.trim()}
          onClick={() => read({ github: github.trim() })}
        >
          Read from GitHub
        </button>
        <button type="button" className="btn btn-small" onClick={onCancel}>
          Cancel
        </button>
      </div>
      {found && (
        <SkillToAdd
          id="skill-new"
          skill={found.skill}
          kept={kept}
          busy={busy}
          add="Add skill"
          onAdd={(unasked, replace) => void act(() => onAdd(found.from, unasked, found.skill.sha256, replace))}
        />
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </section>
  )
}
