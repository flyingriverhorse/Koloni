import { useState } from 'react'
import type { AppSettings, Project } from '../../api/types'
import { GUIDE } from '../guide'
import { Hint } from '../Hint'
import { fromOf, limitOf, Marked, part, Row, sent, typed, useField } from './part'
import { USUAL } from './usual'

/** The most a Longest command may be set to, in minutes: a day (`schemas_settings.LONGEST_MINUTES`). */
const LONGEST_MOST = 1440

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

/** When you’re asked › More (0.1.11; This project's in 0.1.10, Commands and secrets before): how long a
 *  command may take, and what of your secret files commands see - each sent only when changed. `now`: as typed, for
 *  the section's sentence. (Where commands run, and the secret variables they may see, are the Project page's.) */
export function useCommands(settings: AppSettings) {
  const longest = useLongest(settings)
  const secrets = useSecrets(settings)
  return {
    patch: { ...longest.patch, ...secrets.patch },
    valid: longest.valid,
    now: { ...longest.now, ...secrets.now },
    view: (
      <>
        {longest.view}
        {secrets.view}
      </>
    ),
  }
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

/** How long an agent's command, or one of KOLONİ's own test runs, may take (0.1.11): empty is no limit - the default,
 *  0 on the server - else 1 to 1440 minutes; 0 typed, or more than 1440, is refused (not sent). */
function useLongest(settings: AppSettings) {
  const kept = settings.longest_command
  const [text, setText] = useField(typed(kept || null))
  const limit = limitOf(text, LONGEST_MOST)
  const value = limit === null ? 0 : limit
  return {
    patch: sent('longest_command', value, kept),
    valid: value !== undefined,
    now: { longest_command: value ?? kept },
    view: (
      <Row
        label="Longest command (minutes)"
        htmlFor="longest-command"
        from={fromOf(value ?? text, kept, USUAL.longest_command)}
        whyId="longest-command-more"
        doc={GUIDE.settingsCommands}
        why="No limit by default. Set one to stop any command - an agent’s or KOLONİ’s own test run - that runs longer. An agent may still give its own command a shorter one."
        warn={
          value === undefined && (
            <span id="longest-command-note" className="choice-note">
              Empty for no limit, or a whole number from 1 to {LONGEST_MOST}.
            </span>
          )
        }
      >
        <input
          id="longest-command"
          className="input mono"
          inputMode="numeric"
          value={text}
          placeholder="No limit"
          aria-invalid={value === undefined || undefined}
          aria-describedby="longest-command-note longest-command-more"
          onChange={e => setText(e.target.value)}
        />
      </Row>
    ),
  }
}

/** What of your secret files commands see, and the planted test key: each sent only when changed. */
function useSecrets(settings: AppSettings) {
  const hidden = settings.hide_secrets
  const planted = settings.canary
  const [hideSecrets, setHideSecrets] = useField(hidden)
  const [canary, setCanary] = useField(planted)
  return {
    now: { hide_secrets: hideSecrets, canary },
    patch: {
      ...(hideSecrets !== hidden && { hide_secrets: hideSecrets }),
      ...(canary !== planted && { canary }),
    },
    view: (
      <>
        <Marked from={fromOf(hideSecrets, hidden, USUAL.hide_secrets)}>
          <label className="choice">
            <input type="checkbox" checked={hideSecrets} onChange={e => setHideSecrets(e.target.checked)} />
            <span>
              Hide secret files from commands
              <span className="choice-note">
                In the sandbox Copilot run Native has at Full auto, commands see secret files (.env, keys) as blocked.
                Elsewhere, Full auto’s judge looks first at an agent’s read or search of one, and a CLI’s own tools ask
                you (Claude Code, Codex and Copilot run Native: their own checks decide). Turn off only if a command
                must read one.
              </span>
            </span>
          </label>
        </Marked>
        <Marked from={fromOf(canary, planted, USUAL.canary)}>
          <label className="choice">
            <input type="checkbox" checked={canary} onChange={e => setCanary(e.target.checked)} />
            <span>
              Planted test key (canary)
              <span className="choice-note">
                Each message’s commands get a made-up key, <code>KOLONI_CANARY_KEY</code>, that no agent is told of. A
                command, web request, browser or MCP call that would send it out is refused and the work stops: a page,
                file or tool output the agent read may have told it to.
              </span>{' '}
              <Hint id="canary-more" doc={GUIDE.secrets}>
                Claude Code, Codex, Copilot and agy working with their own tools get it too, but KOLONİ sees only what
                reaches it before a tool runs: a web search of their own that asks nothing, a step of Codex run Native
                in a Full auto chat, a key sent without its name, encoded or from a file is not caught. Printed in a
                command’s output it is hidden, and nothing stops.
              </Hint>
            </span>
          </label>
        </Marked>
      </>
    ),
  }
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
