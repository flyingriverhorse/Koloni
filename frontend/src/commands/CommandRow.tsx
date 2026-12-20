import { TerminalWindow } from '@phosphor-icons/react'
import { useState } from 'react'
import { api } from '../api/client'
import type { Command } from '../api/types'
import { StatusLabel } from '../shell/StatusLabel'
import { JUDGED_FROM, TONE_COLOR, commandSeconds, commandStatus } from './commandStatus'
import { outputPreview } from './outputPreview'

/**
 * One command - in the chat, an agent's window and the side panel: what ran, how it ended, its output on demand, all of
 * it a click further (the canvas's Command node had it - the user's, 5 Nov), and Stop while it runs. A CLI's own command
 * that failed is on record as ended with no exit code, its call as failed: it reads as failed.
 */
export function CommandRow({
  command,
  failed = false,
  live = false,
}: {
  command: Command
  failed?: boolean
  live?: boolean
}) {
  const [picked, setOpen] = useState<boolean | null>(null)
  const { label, tone } =
    failed && command.status === 'exited' && command.exit_code === null ? CLI_FAILED : commandStatus(command)
  const seconds = commandSeconds(command)
  // In the chat (`live`): open while output comes and when it failed, until a click says otherwise.
  const open = picked ?? (live && (tone === 'del' || (command.status === 'running' && command.output !== '')))
  return (
    <div className="tool-row">
      <div className="tool-row-top">
        <button type="button" className="tool-row-head" aria-expanded={open} onClick={() => setOpen(!open)}>
          <span style={{ color: TONE_COLOR[tone], display: 'grid' }}>
            <TerminalWindow size={13} className={command.status === 'running' ? 'pulse' : undefined} />
          </span>
          <span className="tool-row-summary mono">{command.command}</span>
          {command.origin === 'cli' && <span className="tool-row-status mono muted">own tool</span>}
          <StatusLabel color={TONE_COLOR[tone]}>{label}</StatusLabel>
          {seconds !== null && <span className="tool-row-status mono muted">{seconds}s</span>}
        </button>
        <StopCommand command={command} />
      </div>
      <OnYourWords command={command} />
      <JudgedRisky command={command} />
      <PrSent command={command} />
      <RanDisposable command={command} />
      {open && <CommandOutput command={command} />}
    </div>
  )
}

const CLI_FAILED = { label: 'failed (its CLI said so)', tone: 'del' as const }
// A command never let go (`decisions._NOT_LET`): no word of yours sent it.
const NOT_LET: readonly string[] = ['refused', 'rejected', 'proposed', 'parked']

/** A push (or a pull request) let go at Full auto on the push question (0.2.1, one key): the sentence of the user's it
 *  went on and the judge's why - or, where the judge could not look, that it went on the Orchestrator's own reading. An
 *  older record of the check of the user's words (gone in 0.2.0) reads as it was kept: ran or not run, on its line. */
function OnYourWords({ command: { judged, status } }: { command: Command }) {
  if (judged?.kind === 'risk')
    return judged.verdict === 'fine' && !NOT_LET.includes(status) ? <Pushed judged={judged} /> : null
  if (!judged || (judged.kind !== 'words' && judged.kind !== '') || judged.verdict === 'ask' || !judged.source)
    return null
  return (
    <div className="tool-row-note muted">
      {judged.verdict === 'run' ? 'Ran without asking' : 'Not run'} · your rule: “{judged.quote}” (
      {JUDGED_FROM[judged.source]})
    </div>
  )
}

/** A push or a pull request let go (`OnYourWords`): where the judge could not look, said so; else the sentence the
 *  judge quoted - or that its yes quoted none -, and the sub-agent that pushed from its worktree. */
function Pushed({ judged }: { judged: NonNullable<Command['judged']> }) {
  const by =
    (judged.by ? ` · by ${judged.by}` : '') +
    (judged.secrets?.length ? ` · sent files named like secrets: ${judged.secrets.join(', ')}` : '')
  if (judged.unjudged)
    return (
      <div className="tool-row-note muted">
        {`KOLONİ's judge could not look at this ${judged.pr ? 'pull request' : 'push'} (${judged.unjudged}): it went on the Orchestrator's own reading of the user's words${by}`}
      </div>
    )
  // (a judge's "fine" of an ordinary command says nothing here: only a push's yes is of `source` message)
  if (!judged.quote && judged.source !== 'message') return null
  return (
    <div className="tool-row-note muted" title={judged.model || undefined}>
      {judged.quote ? (
        <>Ran on KOLONİ's judge's reading - it quoted: “{judged.quote}”</>
      ) : (
        "Ran on KOLONİ's judge's yes"
      )}
      {judged.why ? ` · judge: ${judged.why}` : ''}
      {by}
    </div>
  )
}

/** What a row says of a command that ran unjudged - with the judge's switch off, or where it could not look (R2 of
 *  the s3a fix round) - or, in an old chat, on your Allow on "Not done" (gone in 0.2.1); null for any other. */
function ranSaid(judged: NonNullable<Command['judged']>): string | null {
  if (judged.verdict === 'unasked' || judged.verdict === 'off') return judged.why ?? ''
  return judged.verdict === 'allowed' ? 'Ran on your Allow (Not done, before 0.2.1)' : null
}

/** Full auto's judge (0.1.9; 0.2.1: no command card) under a command's row: one it refused, with its sentence; one a
 *  code limit kept from running (`not_run`), why; one it could not look at, that it ran on its agent's own reading; one
 *  run with the judge switched off, that it was not judged; and,
 *  under each it was told of, what KOLONİ found on its own look ("KOLONİ saw"). Not a "fine", which ran as Full auto
 *  runs any. An old chat's card ("risky", or one still "proposed") reads as its row, with the sentence it was asked on. */
function JudgedRisky({ command }: { command: Command }) {
  const judged = command.judged
  if (judged?.kind !== 'risk') return null
  const saw = judged.facts?.length ? (
    <div className="tool-row-note muted">{`KOLONİ saw: ${judged.facts.join('; ')}`}</div>
  ) : null
  const ran = ranSaid(judged)
  if (ran !== null)
    return (
      <>
        <div className="tool-row-note muted">{ran}</div>
        {saw}
      </>
    )
  if (judged.verdict !== 'risky' && judged.verdict !== 'refuse') return saw
  // (a push refused - the push question's no, or KOLONİ's own hold: KOLONİ's words, 0.2.1)
  const said = judged.not_pushed
    ? `Not pushed: ${judged.why}`
    : judged.not_run
      ? `Not run: ${judged.why}`
      : `KOLONİ's judge${judged.verdict === 'refuse' ? ' refused' : ''}: ${judged.why || 'it gave no reason'}`
  return (
    <>
      <div className="tool-row-note muted" title={judged.model || undefined}>
        {said}
      </div>
      {saw}
    </>
  )
}

/** How a pull request's row starts what it sends (`cards.PR_SHOWN_HEAD`): KOLONİ's line, then the pull request's title
 *  and body as they are sent - the Orchestrator's words, shown quoted, never as KOLONİ's note. */
export const PR_SAYS = 'It reaches beyond this machine (gh) and opens this pull request, as it is sent:'

/** What a pull request sends, as it was sent (0.2.1, gate (f)): its title and body, quoted under its row. */
export function PrSentBlock({ said }: { said: string }) {
  return (
    <pre className="mono cmd-approval-command cmd-approval-sent" aria-label="The pull request it sends">
      {said.slice(PR_SAYS.length + 1)}
    </pre>
  )
}

/** A pull request's row once it is decided: what it sent - its card, while it waits, shows the same. */
function PrSent({ command }: { command: Command }) {
  if (command.status === 'proposed' || !command.danger.startsWith(PR_SAYS)) return null
  return <PrSentBlock said={command.danger} />
}

/** Coordination §4: a delete that ran with no card, as KOLONİ found it disposable where the app's settings allow such deletes - and, where it then failed, that it did (nothing may have gone: PowerShell's error for `rm -rf`, B). */
function RanDisposable({ command }: { command: Command }) {
  const disposable = command.disposable
  if (!disposable?.unasked) return null
  const failed =
    command.status === 'failed_to_start'
      ? 'did not start'
      : command.exit_code !== null && command.exit_code !== 0
        ? `failed: exit ${command.exit_code}`
        : null
  return (
    <div className="tool-row-note muted">
      {failed
        ? `Ran without asking as disposable (${disposable.what}) and ${failed}`
        : `Ran without asking · disposable: ${disposable.what}`}
    </div>
  )
}

/** Its output: the first and last lines, and all of it on "Show all". */
function CommandOutput({ command }: { command: Command }) {
  const [all, setAll] = useState(false)
  const preview = outputPreview(command.output)
  if (command.output === '')
    return (
      <div className="tool-row-detail">
        <pre className="mono muted">{command.status === 'running' ? '(no output yet)' : '(no output)'}</pre>
      </div>
    )
  return (
    <div className="tool-row-detail">
      <pre className="mono">{all ? command.output : preview.head}</pre>
      {preview.omitted > 0 && !all && (
        <>
          <div className="kicker">
            {preview.omitted} lines omitted{' '}
            <button type="button" className="link-btn" onClick={() => setAll(true)}>
              Show all
            </button>
          </div>
          <pre className="mono">{preview.tail}</pre>
        </>
      )}
    </div>
  )
}

/** What a command's Stop does, by what it is (`StopCommand`). */
const STOP_TITLE = {
  cli: 'Ends the CLI’s current answer',
  server: 'Stops the server, with everything it started',
  command: 'Stops this command, with everything it started; its agent goes on',
}

/**
 * Stop while it runs: a server (slice 42b), with all it started; a CLI's own command (B-357), which ends that CLI's turn -
 * KOLONİ does not hold its process; any other (0.1.11: it has no time limit by default), alone - its agent is told and
 * goes on. (One already over says so on its record: nothing to add.)
 */
function StopCommand({ command }: { command: Command }) {
  const own = command.origin === 'cli' && (command.status === 'running' || command.status === 'approved')
  if (!own && command.status !== 'running') return null
  return (
    <button
      type="button"
      className="btn btn-small"
      aria-label={`Stop ${command.command}`}
      title={STOP_TITLE[own ? 'cli' : command.keep_running ? 'server' : 'command']}
      onClick={() => void api.post(`/commands/${command.id}/stop`).catch(() => {})}
    >
      Stop
    </button>
  )
}
