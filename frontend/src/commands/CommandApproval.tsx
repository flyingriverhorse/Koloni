import { Check, Checks, WarningCircle, X } from '@phosphor-icons/react'
import { useState } from 'react'
import { errorText } from '../api/client'
import type { Command } from '../api/types'
import { CardMore } from '../shell/CardMore'
import { useSettings } from '../state/settings'
import { placeLabel, timeLimit } from './commandStatus'

/** `disposable`: run once, and allow such deletes in every project from now on (coordination §4). `line`: run once, and
 *  on a card of Full auto's judge (0.1.9) not ask about this line again in the project. */
export type CommandDecision = 'once' | 'always' | 'disposable' | 'line' | 'reject'

/** How a card of Full auto's judge starts its line (`risk_judge.CARD`), as the server's `cards` knows it too. */
const JUDGE_SAYS = "KOLONİ's judge: "

interface Props {
  command: Command
  /** Why it is asked at every level, as its call's record says (one from a working copy that names the project, say). */
  why?: string | null
  onDecide: (decision: CommandDecision) => Promise<void>
}

/** K5: what a card quotes the user's own sentence for asks and runs, by the action the server read in its line
 *  (`judge.action_of`). */
const AS_YOU_SAID = {
  push: ['push', 'Push'],
  pr: ['open the pull request', 'Open the PR'],
  merge: ['merge the pull request', 'Merge'],
} as const

interface Wording {
  /** The user's sentence, where the card quotes it; null for the plain question. */
  quote: string | null
  verb: string
  run: string
}

/** A card's question and its run button's words. K5 (decision 7): for a push, a pull request opened or merged that a
 *  sentence of the user's own asked for, with no judge model measured to let it run, the question quotes them and the
 *  button runs it "as you said". */
function wording(command: Command): Wording {
  const action = command.judged?.kind === 'said' ? command.judged.action : null
  if (!action) return { quote: null, verb: '', run: 'Run once' }
  const [verb, run] = AS_YOU_SAID[action]
  return { quote: command.judged?.quote ?? '', verb, run: `${run}, as you said` }
}

/** The card's question: the user's sentence in its own reading order (`bdi`), where it is quoted. */
function Question({ words }: { words: Wording }) {
  if (words.quote === null) return <div className="kicker cmd-approval-kicker">Run this command?</div>
  return (
    <div className="kicker cmd-approval-kicker">
      You said “<bdi>{words.quote}</bdi>” — {words.verb} now?
    </div>
  )
}

/** K-yargıç: Full auto's check of the user's words found no line of theirs that covers it. Not its own sentence: a model's
 *  words, which a command's text may have steered, are no reason shown on the card (kept on the record). */
function NothingYouSaid({ judged }: { judged: Command['judged'] }) {
  if (judged?.verdict !== 'ask' || judged.kind === 'said') return null
  return (
    <div role="note" className="cmd-approval-note">
      Nothing you said covers this.
    </div>
  )
}

/** Coordination §4: a delete KOLONİ found disposable, while the app does not allow such deletes yet (0.1.11: in every
 *  project at once). */
function useOffersDisposable(command: Command): boolean {
  const allowed = useSettings(s => s.settings?.disposable_deletes)
  return command.disposable != null && !allowed
}

/** Full auto's judge's card (0.1.9): its box - ticked, Run once also keeps the line from being asked again here. None
 *  where the server keeps nothing for it (`keeps_line`: the judge did not look, or KOLONİ does not know all the line
 *  runs - its folder, a wrapper, a shell's code, a file not found). */
function KeepLine({ command, keep, onKeep }: { command: Command; keep: boolean; onKeep: (on: boolean) => void }) {
  if (!command.keeps_line) return null
  return (
    <label className="choice cmd-approval-keep">
      <input type="checkbox" checked={keep} onChange={e => onKeep(e.target.checked)} />
      <span>Don’t ask about this line again here</span>
    </label>
  )
}

/** Why no rule is offered on a card: a judge's card's has none to pass it, one asked while web is off is asked each
 *  time, and so is any other. */
function noRule(command: Command): string {
  if (command.danger.startsWith(JUDGE_SAYS)) return 'No rule lets a command past Full auto’s judge, so none is offered.'
  return command.web_off ? 'This command is asked every time while web is off.' : 'This command is asked every time.'
}

/** Where Allow such deletes is turned off again: the app's, every project's (0.1.11). */
const TURNED_OFF_IN = 'Settings › When you’re asked (under More)'

/** Under Details: why no rule is offered, and what Allow such deletes turns on. */
function CardNotes({ command, rememberable, offers }: { command: Command; rememberable: boolean; offers: boolean }) {
  if (rememberable && !offers) return null
  return (
    <CardMore>
      {!rememberable && <div>{noRule(command)}</div>}
      {offers && (
        <div>
          KOLONİ checked {command.disposable?.what}: disposable. Allow such deletes in every project runs this one, and
          from now on, in every project, at Auto-edit and Full auto in a chat you watch, such deletes (clean worktrees
          and merged branches you no longer use, build and cache folders) go without a card. {TURNED_OFF_IN} turns it
          off.
        </div>
      )}
    </CardMore>
  )
}

/** A card's answer sent: its buttons held while it goes, and what went wrong said. */
function useDecide(onDecide: Props['onDecide']) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function decide(decision: CommandDecision) {
    setBusy(true)
    setError(null)
    try {
      await onDecide(decision)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return { busy, error, decide }
}

/** Slice 3b: the card of a test command the Orchestrator named, where Run once · Always run · Reject would be asked
 *  (`use_it`, the server's word): Use it makes it the project's own test command - no rule of the chat's -, Not this turns
 *  it down until the Orchestrator names another. Both are this card's own, sent as Always run and Reject are. */
function UseIt({ command, onDecide }: Props) {
  const { busy, error, decide } = useDecide(onDecide)
  const folder = command.cwd && command.cwd !== '.' ? command.cwd : null
  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">
        The Orchestrator says this project’s tests run with <code>{command.command}</code>
        {folder && (
          <>
            {' '}
            (in <code>{folder}/</code>)
          </>
        )}
        . Use it?
      </div>
      <p className="card-said">
        Use it: KOLONİ runs it after every change from now on, in every chat of this project, without asking. You can
        change that on the Project page.
      </p>
      <div className="change-actions">
        <button type="button" className="btn btn-small btn-primary" disabled={busy} onClick={() => decide('always')}>
          <Check size={13} />
          Use it
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('reject')}>
          <X size={13} />
          Not this
        </button>
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/** Asks before a command runs: what, where, and whether to remember the answer - or, for a test command the
 *  Orchestrator named, whether to use it (`UseIt`). */
export function CommandApproval(props: Props) {
  return props.command.use_it ? <UseIt {...props} /> : <Ask {...props} />
}

function Ask({ command, why, onDecide }: Props) {
  const { busy, error, decide } = useDecide(onDecide)
  const [keep, setKeep] = useState(false)
  // The server offers a rule only for commands a rule can safely cover: none for one asked because web is off (K-web-komut).
  const rememberable = command.suggested_prefix !== ''
  const offers = useOffersDisposable(command)
  const words = wording(command)

  return (
    <div className="cmd-approval">
      <Question words={words} />
      <pre className="mono cmd-approval-command">{command.command}</pre>
      {command.danger && (
        // (Deletes, overwrites a git remote or opens a secret file: no rule covers it.)
        <div role="note" className="cmd-approval-danger">
          <WarningCircle size={14} color="var(--warn)" aria-hidden="true" />
          {command.danger}
        </div>
      )}
      {why && why !== command.danger && (
        <div role="note" className="cmd-approval-danger">
          <WarningCircle size={14} color="var(--warn)" aria-hidden="true" />
          {why}
        </div>
      )}
      <NothingYouSaid judged={command.judged} />
      <div className="cmd-approval-where">
        <span className="tag">{placeLabel(command)}</span>
        {command.cwd && command.cwd !== '.' && <span className="mono muted">in {command.cwd}</span>}
        {command.origin === 'cli' ? (
          <span className="mono muted">run by the CLI itself, with its own shell</span>
        ) : command.keep_running ? (
          // (Not in a sandbox: it runs with this command's rights, and serves its page on this machine.)
          <span className="mono muted">keeps running, serves a page</span>
        ) : (
          <span className="mono muted">time limit: {timeLimit(command)}</span>
        )}
      </div>
      <KeepLine command={command} keep={keep} onKeep={setKeep} />
      <div className="change-actions">
        <button
          type="button"
          className="btn btn-small btn-primary"
          disabled={busy}
          onClick={() => decide(keep ? 'line' : 'once')}
        >
          <Check size={13} />
          {words.run}
        </button>
        {rememberable && (
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('always')}>
            <Checks size={13} />
            Always run {command.suggested_prefix}
          </button>
        )}
        {offers && (
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('disposable')}>
            <Checks size={13} />
            Allow such deletes in every project
          </button>
        )}
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => decide('reject')}>
          <X size={13} />
          Reject
        </button>
      </div>
      <CardNotes command={command} rememberable={rememberable} offers={offers} />
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}
