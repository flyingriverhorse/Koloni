import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { AppSettings, AppSettingsPatch, ChatRules } from '../../api/types'
import { useJudgeMeasured } from '../../chat/judgeMeasured'
import { wordsMeasured } from '../../chat/levels'
import { ProjectRules } from '../../commands/ProjectRules'
import { ProjectSites } from '../../commands/Sites'
import { GUIDE } from '../guide'
import { Hint } from '../Hint'
import { OPENING, WHEN_AWAY } from './Agents'
import { useCommands } from './Commands'
import { useJudgeModel } from './JudgeModel'
import { fromOf, Legend, Marked, More, noSubmit, part, Row, Said, useField, within } from './part'
import { askedMore, askedSaid } from './said'
import { USUAL } from './usual'

const AWAY_WHY =
  'Once a card has waited this many minutes - at once while you’re away (☾ Away on a chat’s line) - the Orchestrator picks, says why, and you see it under “Decided for you”: its agents’ questions, going on or stopping at a step limit. It opens a sub-agent on its role’s own model unless that model is at its limit, out of credit, or over this month’s budget; a move onto another model that may cost money, commands it may not run, deleting, reaching outside and Take in still wait.'
const OPENING_WHY =
  'Ask when it matters: only when you approve everything and the sub-agent could write files or run commands. Always: before every sub-agent. Never: sub-agents open on their own.'
/** §8: the judge's box for your words (Check what I said first, K-yargıç) - behind its ⓘ. */
const WORDS_WHY =
  'At Full auto a command that deletes, overwrites or sends something off this machine is put to the judge too: your preferences, this project’s rules as saved on the Memory page (not the folder’s .koloni/rules.md) and your own messages in this chat are read, and it runs without a card only when a line of yours names it; one a line of yours forbids is not run. Secret files, .koloni, files that steer later turns and paths outside the folder are always asked; anything that goes wrong opens the card as before. It works once your Judge model’s measurement has passed - none has yet - or where Check what I said first was kept on from before 0.1.9.'

/** Full auto's judge (0.1.9): what it does and costs, in sight under its box; the rest behind ⓘ. */
const JUDGE_SHOWN =
  'A small model looks at each command the list does not stop. One request of your Judge model (below) for each such command, on your plan or your bill.'
const JUDGE_REST =
  'At Full auto - in a chat you watch, a To-do task’s turn in a chat and a job while you’re away - a command the list does not stop is sent to the model first, with your words: one it finds risky is refused (Refuse and go on, under More) or waits for you on a card (Ask me). Reads, ordinary work (tests, compilers and checkers, local git), and your own test command (unless it runs a program an agent wrote) are not asked about. It is asked even when its provider’s window reads full - it spends credits there as your agents do. Only where its provider refuses it for want of room is another Fast-tier model on another provider asked (two at most); where every one refuses, the command runs as with this switch off, and Ready for you lists the turn’s such commands in one row. One it cannot get an answer for otherwise - no model, no answer it can read - waits for you on a card, and the chat says why. Off: Full auto as before.'
/** What the judge does with a command it finds risky (25 Nov): refused, as Claude Code's auto mode does - a new
 *  install's default since 0.1.13 -, or a card; the row under More. */
const JUDGE_RISKY: [value: AppSettings['judge_risky'], label: string][] = [
  ['refuse', 'Refuse and go on'],
  ['ask', 'Ask me'],
]
const RISKY_WHY =
  'Only while Full auto’s judge is on (above). Refuse and go on (the default since 0.1.13; an install from before keeps its choice): the command does not run - its agent is told a general reason (never the judge’s sentence, which may quote your messages) and goes on another way, with no card and nothing waiting; the command’s row and Decided for you show you the sentence. After 3 refusals in a row (a command that ran ends a row) or 20 in a turn, the agent is told once to stop trying such commands and to say what is left; for the rest of the turn each command only the judge would look at is refused without asking it. Ask me: it waits for you on a card, “KOLONİ’s judge: …”. In a job while you’re away it is always parked for you, and a card the judge could not answer for (no answer in time, none it could read) waits at either.'

/** What a link or Ctrl+K asked of the section, each time with a new count: More open. */
export type AskedFor = { what: 'more'; n: number }

/**
 * Settings › When you’re asked (0.1.11: every project's and chat's; This project's in 0.1.10): Full auto’s judge and the
 * model it asks (kept as it is chosen; The app's Agents before); who answers while you are away and when a sub-agent
 * asks; under More, what the judge does with a command it finds risky, the deletes KOLONİ checks, how long a command
 * may take and what of your secret files commands see.
 * Its Save sends what changed. (What runs without asking, where commands run and the secret variables they may see are
 * the Project page's.)
 */
export function useAsking(settings: AppSettings, more?: number) {
  const judge = useFullAutoJudge(settings)
  const model = useJudgeModel()
  const away = useAway(settings)
  const opening = useOpening(settings)
  const disposable = useDisposableDeletes(settings)
  const commands = useCommands(settings)
  const patch: AppSettingsPatch = {
    ...judge.patch,
    ...away.patch,
    ...opening.patch,
    ...disposable.patch,
    ...commands.patch,
  }
  return part(
    patch,
    away.valid && commands.valid,
    <>
      <Said title="When you’re asked">
        {askedSaid({
          ...judge.now,
          ...away.now,
          ...opening.now,
          judge: model.judge,
          folded: askedMore({ ...disposable.now, ...commands.now }),
        })}
      </Said>
      <h3>Commands</h3>
      {judge.row}
      {model.view}
      <h3>While you’re away</h3>
      {away.row}
      {opening.row}
      <More count={5} set={askedMore(settings)} bad={!commands.valid} asked={more}>
        {judge.risky}
        {disposable.row}
        {commands.view}
      </More>
      <Legend />
    </>,
  )
}

/** `useAsking`'s row for while you are away: who answers a card that waits, and after how long. */
function useAway(settings: AppSettings) {
  const savedAway = settings.when_away
  const savedMinutes = settings.away_minutes
  const [whenAway, setWhenAway] = useField(savedAway)
  const [minutesText, setMinutesText] = useField(String(savedMinutes))
  const awayMinutes = within(minutesText, 0, 1440)
  const awayFrom = fromOf(
    [whenAway, minutesText.trim()],
    [savedAway, String(savedMinutes)],
    [USUAL.when_away, String(USUAL.away_minutes)],
  )
  return {
    patch: {
      ...(whenAway !== savedAway && { when_away: whenAway }),
      ...(awayMinutes !== undefined && awayMinutes !== savedMinutes && { away_minutes: awayMinutes }),
    },
    valid: awayMinutes !== undefined,
    now: { when_away: whenAway, away_minutes: awayMinutes ?? savedMinutes },
    row: (
      <Row
        label="When you’re away"
        htmlFor="when-away"
        doc={GUIDE.answeringForYou}
        why={AWAY_WHY}
        from={awayFrom}
        warn={
          <>
            {awayMinutes === undefined && <span className="choice-note">0 (at once) to 1440 minutes.</span>}
            {whenAway === 'lead' && (
              <span className="choice-note">
                An Orchestrator on a CLI uses one request of your plan for each answer.
              </span>
            )}
          </>
        }
      >
        <select
          id="when-away"
          className="input"
          value={whenAway}
          onChange={e => setWhenAway(e.target.value as AppSettings['when_away'])}
        >
          {WHEN_AWAY.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>{' '}
        <span className="set-inline">
          after{' '}
          <input
            id="away-minutes"
            className="input mono set-short"
            inputMode="numeric"
            aria-label="Minutes before the Orchestrator answers"
            value={minutesText}
            aria-invalid={awayMinutes === undefined || undefined}
            onChange={e => setMinutesText(e.target.value)}
          />{' '}
          min
        </span>
      </Row>
    ),
  }
}

/** `useAsking`'s row for when a sub-agent asks before it opens. */
function useOpening(settings: AppSettings) {
  const savedApproval = settings.spawn_approval
  const [approval, setApproval] = useField(savedApproval)
  return {
    patch: approval !== savedApproval ? { spawn_approval: approval } : {},
    now: { spawn_approval: approval },
    row: (
      <Row
        label="Opening a sub-agent"
        htmlFor="spawn-approval"
        doc={GUIDE.settingsAsking}
        why={OPENING_WHY}
        from={fromOf(approval, savedApproval, USUAL.spawn_approval)}
        warn={approval === 'never' && <span className="choice-note">Sub-agents open on their own, in every chat.</span>}
      >
        <select
          id="spawn-approval"
          className="input"
          value={approval}
          onChange={e => setApproval(e.target.value as AppSettings['spawn_approval'])}
        >
          {OPENING.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Row>
    ),
  }
}

/** `useAsking`'s switch for Full auto's judge (0.1.9), on unless turned off; what it costs in sight, the rest behind ⓘ -
 *  under it its box for your words (§8), which may be ticked only once measured, and always unticked; and, for More
 *  (`risky`, 0.1.11), what it does with a command it finds risky (refused unless you say Ask me, 0.1.13; not while it
 *  is off). */
function useFullAutoJudge(settings: AppSettings) {
  const [on, setOn] = useField(settings.full_auto_judge)
  const [words, setWords] = useField(settings.judge_words)
  const [risky, setRisky] = useField(settings.judge_risky)
  const measured = useJudgeMeasured(!wordsMeasured(settings)) || wordsMeasured(settings)
  const locked = !measured && !words
  return {
    patch: {
      ...(on !== settings.full_auto_judge && { full_auto_judge: on }),
      ...(words !== settings.judge_words && { judge_words: words }),
      ...(risky !== settings.judge_risky && { judge_risky: risky }),
    },
    // (Its box for your words does nothing until its measurement has passed: the sentence says what is so.)
    now: { full_auto_judge: on, judge_words: words && measured, judge_risky: risky },
    row: (
      <>
        <Marked from={fromOf(on, settings.full_auto_judge, USUAL.full_auto_judge)}>
          <label className="choice">
            <input type="checkbox" checked={on} onChange={e => setOn(e.target.checked)} />
            <span>
              Full auto’s judge
              <span className="choice-note">
                {JUDGE_SHOWN} <Hint doc={GUIDE.fullAutoJudge}>{JUDGE_REST}</Hint>
              </span>
            </span>
          </label>
        </Marked>
        <div className="set-sub">
          <Marked from={fromOf(words, settings.judge_words, USUAL.judge_words)}>
            <label className={`choice${locked ? ' choice-disabled' : ''}`}>
              <input type="checkbox" checked={words} disabled={locked} onChange={e => setWords(e.target.checked)} />
              <span>
                It also lets a delete or a push run when a line you saved names it
                {measured ? '' : ' (after its measurement)'} <Hint doc={GUIDE.checkWhatISaid}>{WORDS_WHY}</Hint>
              </span>
            </label>
          </Marked>
        </div>
      </>
    ),
    risky: (
      <Row
        label="When the judge finds a command risky"
        htmlFor="judge-risky"
        doc={GUIDE.fullAutoJudge}
        why={RISKY_WHY}
        from={fromOf(risky, settings.judge_risky, USUAL.judge_risky)}
      >
        <select
          id="judge-risky"
          className="input"
          value={risky}
          disabled={!on}
          onChange={e => setRisky(e.target.value as AppSettings['judge_risky'])}
        >
          {JUDGE_RISKY.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </Row>
    ),
  }
}

/** `useAsking`'s switch for what KOLONİ checks is disposable (coordination §4): such a delete goes without a card where it is on. */
function useDisposableDeletes(settings: AppSettings) {
  const [allowed, setAllowed] = useField(settings.disposable_deletes)
  return {
    patch: allowed === settings.disposable_deletes ? {} : { disposable_deletes: allowed },
    now: { disposable_deletes: allowed },
    row: (
      <Marked from={fromOf(allowed, settings.disposable_deletes, USUAL.disposable_deletes)}>
        <label className="choice">
          <input type="checkbox" checked={allowed} onChange={e => setAllowed(e.target.checked)} />
          <span>
            Agents may delete what is disposable without asking
            <span className="choice-note">
              (clean worktrees and merged branches you no longer use, build and cache folders) - at Auto-edit and Full
              auto, in a chat you watch, in every project. KOLONİ checks each one first; any other delete asks as
              before.
            </span>
          </span>
        </label>
      </Marked>
    ),
  }
}

/**
 * Runs without asking, as a row (0.1.10; on the Project page since 0.1.11): what it is, and the project's sites and
 * each chat's commands and requests a click away, read once shown (a host half typed there goes when they are hidden).
 * Each is removed there at once, not by Save.
 * `asked`: shown (Ctrl+K's Project › Runs without asking), each time with a new count.
 */
export function Rules({
  projectId,
  chat,
  asked,
}: {
  projectId: string
  chat?: { id: string; title: string }
  asked?: number
}) {
  // The project's sites, counted into each chat's "run without asking" on the Project page.
  const [siteCount, setSiteCount] = useState(0)
  const [open, setOpen] = useState(asked !== undefined)
  const [seen, setSeen] = useState(asked)
  if (asked !== seen) {
    setSeen(asked)
    if (asked !== undefined) setOpen(true)
  }
  const rules = useRuleCount(projectId, open)
  return (
    <>
      {/* (No cell: a list of its own, each removed at once - its place keeps the row in line with those that have one.) */}
      <Row
        label="Runs without asking"
        from={null}
        warn={
          <span className="choice-note">
            {rules !== null && `${rules} rule${rules === 1 ? '' : 's'}: `}The project’s sites, for every chat, and each
            chat’s own “Always run” commands and requests: each is removed there at once.
          </span>
        }
      >
        <button
          type="button"
          className="btn btn-small"
          aria-expanded={open}
          aria-controls={open ? 'rules-without-asking' : undefined}
          onClick={() => setOpen(!open)}
        >
          {open ? 'Hide the rules' : 'Show the rules'}
        </button>
      </Row>
      {open && (
        // (Saved rule by rule: Enter in a field or on a box of theirs sends nothing of the section's Save. No control of
        // its own - its fields' Enter stops here on its way to the form.)
        <div id="rules-without-asking" role="presentation" className="set-rules" onKeyDown={noSubmit}>
          <ProjectSites projectId={projectId} onCount={setSiteCount} />
          <ProjectRules projectId={projectId} chat={chat} sites={siteCount} />
        </div>
      )}
    </>
  )
}

/**
 * How many rules run without asking here - the project's sites and each chat's commands and requests - read without
 * opening them, and again each time they are shown or hidden (a rule removed there). null until read.
 */
function useRuleCount(projectId: string, open: boolean) {
  const [count, setCount] = useState<number | null>(null)
  useEffect(() => {
    let live = true
    Promise.all([
      api.get<unknown[]>(`/projects/${projectId}/sites`),
      api.get<ChatRules[]>(`/projects/${projectId}/allowed`),
    ]).then(
      ([sites, chats]) =>
        live &&
        Array.isArray(sites) &&
        Array.isArray(chats) &&
        setCount(sites.length + chats.reduce((sum, one) => sum + one.commands.length + one.web.length, 0)),
      () => undefined,
    )
    return () => {
      live = false
    }
  }, [projectId, open])
  return count
}
