import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { OthersInstructions, Project } from '../api/types'

/**
 * At the top of the Project page (over every section of Settings' This project before 0.1.11): another project's
 * agent instructions found here, and a .koloni/ file not read.
 */
export function FolderNotes({ project, koloni }: { project: Project; koloni: Project['koloni'] | undefined }) {
  // Another project's CLAUDE.md, AGENTS.md, .claude/... below this folder (K-yabanci-talimat): looked for once the page opens.
  // shortcut: said only here, not in the chat when a CLI agent starts; add a note there if users miss it.
  const [others, setOthers] = useState<OthersInstructions | null>(null)
  useEffect(() => {
    // (Not looked for, or an older server: nothing to say.)
    api.get<OthersInstructions>(`/projects/${project.id}/others-instructions`).then(setOthers, () => {})
  }, [project.id])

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
    </>
  )
}
