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
  dockerAvailable: boolean
  dockerError: string | null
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

/** The Project page › Commands (0.1.11): where its commands run, and the secret variables they may see. The three of
 *  where they run are sent together, whole, with any change of the two - as the Commands section's Save did. */
export function useProjectCommands(project: Project, where: Where) {
  const runOn = useRunOn(project, where)
  const passEnv = usePassEnv(project)
  const changed = runOn.moved || Object.keys(passEnv.patch).length > 0
  return part(
    { ...(changed && runOn.patch), ...passEnv.patch },
    runOn.valid,
    <>
      {runOn.view}
      {passEnv.view}
    </>,
    { take: runOn.take },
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

/** Where commands run: this machine, or a Docker container with its image and network. */
function useRunOn(project: Project, where: Where) {
  const kept = project.docker_image ?? ''
  const [location, setLocation] = useState(project.exec_location)
  const [image, setImage] = useState(kept)
  const [network, setNetwork] = useState(project.docker_network)
  // Already on Docker: keep the option selectable so the choice stays visible.
  const dockerSelectable = where.dockerAvailable || project.exec_location === 'docker'
  return {
    patch: { exec_location: location, docker_image: image.trim() || null, docker_network: network },
    valid: location === 'host' || image.trim() !== '',
    moved: location !== project.exec_location || image.trim() !== kept || network !== project.docker_network,
    take: (now: Project) => {
      setLocation(now.exec_location)
      setImage(now.docker_image ?? '')
      setNetwork(now.docker_network)
    },
    view: (
      <>
        <Marked from={fromOf(location, project.exec_location, USUAL.exec_location)}>
          <h4>Run commands on</h4>
        </Marked>
        <label className="choice">
          <input type="radio" name="exec-location" checked={location === 'host'} onChange={() => setLocation('host')} />
          <span>
            This machine
            <span className="choice-note">
              Uses the project's own tools as they are. Commands are not isolated.
              {shellSaid(where.shell, where.shellNote)}
            </span>
          </span>
        </label>
        <label className={`choice${dockerSelectable ? '' : ' choice-disabled'}`}>
          <input
            type="radio"
            name="exec-location"
            checked={location === 'docker'}
            disabled={!dockerSelectable}
            onChange={() => setLocation('docker')}
          />
          <span>
            Docker container
            <span className="choice-note">
              A fresh container per command with this folder mounted. Only the folder is kept.
            </span>
          </span>
        </label>
        {/* One line under the choice; what Docker itself said is a click away. */}
        {!where.dockerAvailable && where.dockerError && (
          <div className="alert docker-down">
            <span>Docker is not running: a container cannot be chosen.</span>
            <Hint doc={GUIDE.projectCommands}>{where.dockerError}</Hint>
          </div>
        )}
        {location === 'docker' && (
          <>
            <Row label="Image" htmlFor="docker-image" from={fromOf(image.trim(), kept, '')}>
              <input
                id="docker-image"
                className="input mono"
                value={image}
                onChange={e => setImage(e.target.value)}
                placeholder="python:3.12"
              />
            </Row>
            <Marked from={fromOf(network, project.docker_network, USUAL.docker_network)}>
              <label className="choice">
                <input type="checkbox" checked={network} onChange={e => setNetwork(e.target.checked)} />
                <span>Allow network access</span>
              </label>
            </Marked>
          </>
        )}
      </>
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
                In Docker and in Copilot’s sandbox, commands see secret files (.env, keys) as empty or blocked.
                Elsewhere, an agent’s read or search of one asks you first. Turn off only if a command must read one.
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
                reaches its hook before each tool: a web search of their own that asks nothing, a key sent without its
                name, encoded or from a file is not caught. Printed in a command’s output it is hidden, and nothing
                stops.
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
