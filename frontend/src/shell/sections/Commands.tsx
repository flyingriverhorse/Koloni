import { useState } from 'react'
import type { Project } from '../../api/types'
import { GUIDE } from '../guide'
import { fromOf, part, Row } from './part'

/** Where commands run, as this machine says it: which shell, and what 5.1 costs (K-pwsh; B-324: its Set-Content writes a BOM). */
function shellSaid(shell: string | null | undefined, shellNote: string | null | undefined) {
  if (shellNote) return ` ${shellNote}.`
  if (shell === 'Windows PowerShell')
    return ' PowerShell 7 not found: commands run in Windows PowerShell 5.1, where Set-Content writes a UTF-8 BOM — install PowerShell 7 to avoid it.'
  return shell ? ` Commands run in ${shell}.` : ''
}

export interface Where {
  shell?: string | null
  shellNote?: string | null
}

/** The Project page › Commands (0.1.11): where its commands run - this machine, since 0.2.1 the only place - and the
 *  secret variables they may see. */
export function useProjectCommands(project: Project, where: Where) {
  const passEnv = usePassEnv(project)
  return part(
    passEnv.patch,
    true,
    <>
      <p className="choice-note">
        Commands run on this machine, as you, with the project's own tools: KOLONİ does not isolate them.
        {shellSaid(where.shell, where.shellNote)}
      </p>
      {passEnv.view}
    </>,
  )
}

/** The secret variables commands may see, by name (the Project page's since 0.1.11): sent only when changed. */
function usePassEnv(project: Project) {
  // (A server older than the page has no such field yet - K-ayar-cokme.)
  const passed = project.pass_env ?? ''
  const [passEnv, setPassEnv] = useState(passed)
  return {
    patch: passEnv.trim() === passed ? {} : { pass_env: passEnv.trim() },
    view: (
      <Row
        label="Secret variables commands may see"
        htmlFor="pass-env"
        from={fromOf(passEnv.trim(), passed, '')}
        whyId="pass-env-more"
        doc={GUIDE.projectCommands}
        why="Names, comma-separated. Any other variable named like a secret is held back from commands."
        warn={
          project.held_env?.length > 0 && (
            <span id="pass-env-note" className="choice-note">
              Held back from commands: {project.held_env.join(', ')}
            </span>
          )
        }
      >
        <input
          id="pass-env"
          className="input mono"
          value={passEnv}
          maxLength={2000}
          placeholder="OPENAI_API_KEY, NPM_TOKEN"
          aria-describedby="pass-env-note pass-env-more"
          onChange={e => setPassEnv(e.target.value)}
        />
      </Row>
    ),
  }
}
