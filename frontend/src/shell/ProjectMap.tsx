import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Project, ProjectMap as MapOf } from '../api/types'

/** The root as a part where no project file makes it one: its test command runs on the whole project. */
const WHOLE: MapOf['parts'][number] = {
  path: './',
  language: 'none',
  files: 0,
  more: false,
  agents_md: false,
  test: null,
  edited: false,
}
import { useApp } from '../state/store'
import { useDraft } from './Modal'

/** The map in a line: the project, whether it is in git, how many parts - and that not every folder was looked in. */
const mapLine = (name: string, map: MapOf, parts: number) => (
  <p>
    {name} ({[map.git && 'git', `${parts} ${parts === 1 ? 'part' : 'parts'}`].filter(Boolean).join(', ')})
    {map.partial && <span className="muted"> · not every folder was looked in</span>}
  </p>
)

/** A part's test command saved or taken back: the project is read again - After a change names the commands that run. */
const reread = (id: string) =>
  api.get<Project>(`/projects/${id}`).then(
    read => useApp.setState(s => ({ projects: s.projects.map(p => (p.id === read.id ? read : p)) })),
    () => {},
  )

/** A part's empty test box (slice 3b: nothing is guessed): yours saved empty is no test; else the command kept for its
 *  folder (a part's "web/" is kept as "web", in one case) - the Orchestrator's ("named"; "turned down" where you said
 *  Not this on its card: not run) or KOLONİ's of before 0.1.11 ("kept") -, or that the Orchestrator is asked at the
 *  turn's end. */
const hintOf = (project: Project, part: MapOf['parts'][number]) => {
  const folder = part.path === './' ? '.' : part.path.replace(/\/$/, '').toLowerCase()
  const one = Object.entries(project.tests_found ?? {}).find(([key]) => key.toLowerCase() === folder)?.[1]
  const named = !part.edited && typeof one?.command === 'string' && one.command ? one.command : null
  const label = one?.refused ? 'turned down' : one?.from === 'orchestrator' ? 'named' : 'kept'
  return {
    placeholder: part.edited ? 'no test' : (named ?? 'the Orchestrator is asked at the turn’s end'),
    named,
    label,
  }
}

/** Beside Refresh: what was last done - or, before the map (or why it is not) is read, that it is looked for. */
const statusSaid = (map: MapOf | null, error: string | null, said: string) => (map || error ? said : 'Looking…')

/**
 * K-buyuk-proje: the project map - its parts, found by their files without any model, each
 * test command typed over in place and saved at once (Enter or Save), not by the project's Save.
 * Every button is type="button": this sits in the Project page's form, whose submit would send
 * the project's settings.
 */
export function ProjectMap({ project }: { project: Project }) {
  const [map, setMap] = useState<MapOf | null>(null)
  // What is typed in a part's test box, by its path, until it is saved or taken back.
  const [typed, setTyped] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [said, setSaid] = useState('')

  async function act(work: () => Promise<MapOf>, done = '') {
    setBusy(true)
    setError(null)
    setSaid('')
    try {
      setMap(await work())
      setSaid(done)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    api.get<MapOf>(`/projects/${project.id}/map`).then(setMap, err => setError(errorText(err)))
  }, [project.id])
  const forget = (path: string) =>
    setTyped(was => Object.fromEntries(Object.entries(was).filter(([key]) => key !== path)))

  const save = (path: string) =>
    act(async () => {
      const saved = await api.put<MapOf>(`/projects/${project.id}/map/test`, { path, command: typed[path] ?? '' })
      forget(path)
      void reread(project.id)
      return saved
    }, 'Saved')

  // Yours taken away: the Orchestrator names the part's command again.
  const reset = (path: string) =>
    act(async () => {
      await api.delete(`/projects/${project.id}/map/test?path=${encodeURIComponent(path)}`)
      forget(path)
      void reread(project.id)
      return api.get<MapOf>(`/projects/${project.id}/map`)
    }, 'Saved')

  // (0.1.7: the root is a part you may set a test command for even where no project file makes it one)
  const found = map?.parts ?? []
  const parts = map && !found.some(part => part.path === './') ? [WHOLE, ...found] : found
  // A test command typed over and not saved: the Project page's window asks before it closes.
  useDraft(parts.some(part => part.path in typed && typed[part.path].trim() !== (part.test ?? '')))
  return (
    <>
      <h4>Project map</h4>
      <span className="choice-note">
        The parts of this folder, found by their files (pyproject.toml, package.json, Cargo.toml…) without asking a
        model. A new chat’s Orchestrator is told of them when there is more than one. A test command runs in its part’s
        folder; saved empty, the part has no test; removed, the Orchestrator is asked for it. A command you write here
        runs in its part without a card, at every level; one the Orchestrator named is asked as any command.
      </span>
      {map && mapLine(project.name, map, found.length)}
      {map && found.length === 0 && (
        <p className="muted">
          No part found: no folder has a project file. A test command for the whole project still runs from its root.
        </p>
      )}
      {parts.length > 0 && (
        <table className="usage-table project-map" aria-label="Parts of this folder">
          <thead>
            <tr>
              <th scope="col">Folder</th>
              <th scope="col">Language</th>
              <th scope="col">Files</th>
              <th scope="col">AGENTS.md</th>
              <th scope="col">Test command</th>
            </tr>
          </thead>
          <tbody>
            {parts.map(part => {
              const value = typed[part.path] ?? part.test ?? ''
              const hint = hintOf(project, part)
              const changed = part.path in typed && typed[part.path].trim() !== (part.test ?? '')
              return (
                <tr key={part.path}>
                  <th scope="row" className="mono">
                    {part.path}
                  </th>
                  <td>{part.language === 'none' ? 'the whole project' : part.language}</td>
                  <td>{part.more ? `${part.files}+` : part.files}</td>
                  <td>{part.agents_md ? '✓' : <span className="muted">✗</span>}</td>
                  <td>
                    <span className="also-in-row">
                      <input
                        className="input mono"
                        aria-label={`Test command for ${part.path}`}
                        value={value}
                        maxLength={500}
                        placeholder={hint.placeholder}
                        onChange={e => setTyped({ ...typed, [part.path]: e.target.value })}
                        onKeyDown={e => {
                          if (e.key === 'Enter') {
                            e.preventDefault() // (not the settings' form)
                            if (changed && !busy) void save(part.path)
                          } else if (e.key === 'Escape') {
                            e.stopPropagation() // (it forgets what is typed here; the window it is in stays)
                            forget(part.path)
                          }
                        }}
                      />
                      {changed ? (
                        <button
                          type="button"
                          className="btn btn-small"
                          disabled={busy}
                          onClick={() => void save(part.path)}
                        >
                          Save
                        </button>
                      ) : part.edited ? (
                        <button
                          type="button"
                          className="btn btn-small"
                          aria-label={`Remove your command for ${part.path}`}
                          disabled={busy}
                          onClick={() => void reset(part.path)}
                        >
                          Remove
                        </button>
                      ) : (
                        hint.named && <span className="muted">{hint.label}</span>
                      )}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
      {map?.not_copied.length ? (
        <p className="choice-note">Not copied (git ignores, the project is big): {map.not_copied.join(', ')}</p>
      ) : null}
      {map?.big && !map.git && <p className="choice-note">Too big to copy: agents work in the folder itself.</p>}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <div className="role-actions">
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() => void act(() => api.post<MapOf>(`/projects/${project.id}/map/refresh`), 'Refreshed')}
        >
          Refresh
        </button>
        <span role="status" className="muted">
          {statusSaid(map, error, said)}
        </span>
      </div>
    </>
  )
}
