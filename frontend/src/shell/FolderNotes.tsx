import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { OthersInstructions, Project } from '../api/types'
import type { Setter } from './sections/part'

/** Where it asks commands to run, or only the Docker image they use (false: neither is asked). */
function commandsAsked(asks: Project['koloni']['asks'], project: Project) {
  const where = asks.exec_location ?? project.exec_location
  const image = 'docker_image' in asks ? asks.docker_image : project.docker_image
  return asks.exec_location || (where === 'docker' && 'docker_image' in asks)
    ? where === 'docker'
      ? `run commands in Docker image ${image}`
      : 'run commands on this machine'
    : 'docker_image' in asks && `use the Docker image ${image ?? 'none'}`
}

/** What the folder’s .koloni/settings.json asks for that is not saved here, in words: “run commands in Docker image X, with network access”. */
function askedFor(asks: Project['koloni']['asks'], project: Project): string {
  const parts = [
    commandsAsked(asks, project),
    'docker_network' in asks && (asks.docker_network ? 'with network access' : 'without network access'),
    asks.search_order &&
      (asks.search_order === 'cli' ? 'search with a CLI first' : 'search with the built-in search first'),
  ]
  return parts.filter(Boolean).join(', ')
}

/**
 * At the top of the Project page (over every section of Settings › This project before 0.1.11): another project's
 * agent instructions found here, a .koloni/ file not read, and what .koloni/settings.json asks.
 */
export function FolderNotes({
  project,
  koloni,
  onUseKoloni,
  take,
}: {
  project: Project
  koloni: Project['koloni'] | undefined
  /** The user's yes to what the folder's .koloni/settings.json asks for, as the card showed it; the project as it is then saved. */
  onUseKoloni?: (asks: Project['koloni']['asks']) => Promise<Project>
  take: (now: Project) => void
}) {
  // What the folder's settings ask for, until "Not now": asked again when the page is opened again.
  // shortcut: asked only here, not when the folder is opened; show it in the chat if users miss it.
  const [notNow, setNotNow] = useState(false)
  const [useError, setUseError] = useState<string | null>(null)
  const asks = koloni && !notNow && Object.keys(koloni.asks).length > 0 ? askedFor(koloni.asks, project) : ''
  // Another project's CLAUDE.md, AGENTS.md, .claude/... below this folder (K-yabanci-talimat): looked for once the page opens.
  // shortcut: said only here, not in the chat when a CLI agent starts; add a note there if users miss it.
  const [others, setOthers] = useState<OthersInstructions | null>(null)
  useEffect(() => {
    // (Not looked for, or an older server: nothing to say.)
    api.get<OthersInstructions>(`/projects/${project.id}/others-instructions`).then(setOthers, () => {})
  }, [project.id])

  async function takeThem() {
    if (!onUseKoloni || !koloni) return
    setUseError(null)
    try {
      // The form shows what is saved now, with nothing of it left to save.
      take(await onUseKoloni(koloni.asks))
    } catch (err) {
      setUseError(errorText(err))
    }
  }

  return (
    <>
      {others && others.paths.length > 0 && (
        <p className="alert">
          Another project’s agent instructions are in this folder: {others.paths.join(', ')}
          {others.more > 0 && ` +${others.more} more`} (CLI agents load them by themselves)
          {others.partial && '. Not every folder was looked in'}
        </p>
      )}
      {koloni?.broken.map(line => (
        <p key={line} className="alert">
          {line}
        </p>
      ))}
      {asks && <Asks asks={asks} takeThem={takeThem} setNotNow={setNotNow} useError={useError} />}
    </>
  )
}

function Asks({
  asks,
  takeThem,
  setNotNow,
  useError,
}: {
  asks: string
  takeThem: () => Promise<void>
  setNotNow: Setter<boolean>
  useError: string | null
}) {
  return (
    <div role="group" aria-label="This folder’s settings" className="alert">
      <span>This folder’s settings ask to {asks} — use them?</span>
      <div className="role-actions">
        <button type="button" className="btn btn-small btn-primary" onClick={() => void takeThem()}>
          Use them
        </button>
        <button type="button" className="btn btn-small" onClick={() => setNotNow(true)}>
          Not now
        </button>
      </div>
      {useError && <span role="alert">{useError}</span>}
    </div>
  )
}
