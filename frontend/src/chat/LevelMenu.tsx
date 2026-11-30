import { Check, Warning } from '@phosphor-icons/react'
import { type KeyboardEvent, useId } from 'react'
import type { PermissionMode } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { usePanel } from '../shell/usePanel'
import { useJudgeMeasured } from './judgeMeasured'
import {
  type Checks,
  checksOn,
  checksSaid,
  checksValue,
  type JudgeWords,
  LEVELS,
  levelOf,
  NO_CHECKS_AT_FULL_AUTO,
  PLAN_FIRST,
  RUNS_UNASKED,
} from './levels'

const MODES = Object.keys(LEVELS) as PermissionMode[]

/** The arrows move the focus to the level before or after, no further than the first and the last. */
function moveBetween(event: KeyboardEvent<HTMLDivElement>) {
  const by = { ArrowDown: 1, ArrowUp: -1 }[event.key]
  if (!by) return
  event.preventDefault()
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role=menuitemradio]'))
  const at = items.indexOf(document.activeElement as HTMLElement)
  items[Math.max(0, Math.min(items.length - 1, at + by))]?.focus()
}

/** A hexagon of the comb, its center at `x`. */
const cell = (x: number) => `${x},1 ${x + 4.5},3.5 ${x + 4.5},10.5 ${x},13 ${x - 4.5},10.5 ${x - 4.5},3.5`

/** How far the agents may go, as comb cells: one filled for Ask, two for Auto-edit, three for Full auto. Drawn only. */
function Comb({ cells }: { cells: number }) {
  return (
    <svg className="comb" width="34" height="14" viewBox="0 0 34 14" aria-hidden>
      {[5, 17, 29].map((x, i) => (
        <polygon key={x} points={cell(x)} data-cell={i < cells ? 'on' : 'off'} />
      ))}
    </svg>
  )
}

interface Props {
  /** null: not known yet (before the first chat, Settings not read). */
  mode: PermissionMode | null
  onMode: (mode: PermissionMode) => void
  planFirst: boolean
  /** Turn Plan first on or off; without it there is no conversation to set it on. */
  onPlanFirst?: (on: boolean) => void
  /** 0.1.9: Full auto's judge, the app's (0.1.11: every project's) - and its setter, none in a plain chat. */
  judge?: boolean
  onJudge?: (on: boolean) => void
  /** §8: what the judge does with your words - its box off, on, or on but not until its measurement. */
  judgeWords?: JudgeWords
  /** What it does with a command it finds risky, the app's (Settings › When you’re asked). */
  judgeRisky?: JudgeRisky
  /** S10: Check after a change for this chat; without it (a plain chat, nothing to check) no switch. */
  checks?: Checks
  /** Full auto on this machine (not in Docker): commands run here without asking - a mark on the control, and said in
   *  its title, to a screen reader, and in its menu (0.1.11; it was a line of its own over the message box). */
  warn?: boolean
}

type JudgeRisky = 'refuse' | 'ask'
const JUDGE =
  'Before a command runs at Full auto or while you’re away, a small model looks at it first: one the list doesn’t stop '
const RISKY: Record<JudgeRisky, string> = {
  refuse: 'is refused if it looks risky (while you’re away, it is parked for you)',
  ask: 'waits for you if it looks risky',
}
const JUDGE_WORDS = '; a harmful-looking one runs without a card only where a line of yours names it'
/** The judge's line: what it does with a risky command, its part for your words only where its box is on, and " (after
 *  its measurement)" until then. */
const judgeSays = (words: JudgeWords, risky: JudgeRisky) =>
  `${JUDGE}${RISKY[risky]}${words === 'off' ? '' : JUDGE_WORDS}${words === 'unmeasured' ? ' (after its measurement)' : ''}.`

/** A switch row of the panel: its name and what it does. */
function SwitchRow({
  id,
  name,
  says,
  on,
  onChange,
}: {
  id: string
  name: string
  says: string
  on: boolean
  onChange: (on: boolean) => void
}) {
  return (
    <label className="level-row">
      <input
        type="checkbox"
        role="switch"
        className="switch"
        checked={on}
        aria-labelledby={id}
        aria-describedby={`${id}-says`}
        onChange={e => onChange(e.target.checked)}
      />
      <span className="level-words">
        <span id={id} className="level-name">
          {name}
        </span>
        <span id={`${id}-says`} className="level-says">
          {says}
        </span>
      </span>
    </label>
  )
}

/** Behind the switch's ⓘ: the guide's Checked page says the rest. */
const CHECKS_WHY =
  'What KOLONİ tests and reviews after a turn that changed code, and what each line under the answer means.'

/** S10: Test and review changes, beside Plan first - its ⓘ the guide's Checked page; at Full auto with it off, one line on what that leaves (never locked). */
function ChecksRow({ id, mode, checks }: { id: string; mode: PermissionMode | null; checks: Checks }) {
  const on = checksOn(checks)
  return (
    <>
      <div className="level-row-hint">
        <SwitchRow
          id={`${id}-checks`}
          name="Test and review changes"
          says={checksSaid(checks)}
          on={on}
          onChange={next => checks.onChange(checksValue(next, checks.project))}
        />
        <Hint doc={GUIDE.checked}>{CHECKS_WHY}</Hint>
      </div>
      {mode === 'full_auto' && !on && <p className="level-says level-warn">{NO_CHECKS_AT_FULL_AUTO}</p>}
    </>
  )
}

/** Under the levels, the switch at Full auto: the judge (0.1.9; Check what I said first is its question since §8) -
 *  the app's since 0.1.11, so it says it changes every project; none without its setter (a plain chat). */
function ProjectSwitches(p: {
  id: string
  judge: boolean
  onJudge?: (on: boolean) => void
  words: JudgeWords
  risky: JudgeRisky
}) {
  // (the box on and no old choice: its words work where the Judge model was measured)
  const measured = useJudgeMeasured(p.words === 'unmeasured' && Boolean(p.onJudge))
  if (!p.onJudge) return null
  return (
    <SwitchRow
      id={`${p.id}-judge`}
      name="Full auto’s judge"
      says={`${judgeSays(measured ? 'on' : p.words, p.risky)} On or off, in every project.`}
      on={p.judge}
      onChange={p.onJudge}
    />
  )
}

/** The control's name: its level, and what is on beside it. */
const nameOf = (mode: PermissionMode | null, planFirst: boolean, unchecked: boolean) =>
  `Permission level: ${levelOf(mode).name}${planFirst ? ', Plan first on' : ''}${unchecked ? ', no checks' : ''}`

/** The control's title: that commands run unasked first, where they do; then its level, Plan first, no checks. */
const titleOf = (mode: PermissionMode | null, planFirst: boolean, unchecked: boolean, warn?: boolean) =>
  `${warn ? `${RUNS_UNASKED} ` : ''}${levelOf(mode).name}: ${levelOf(mode).says}${planFirst ? `. Plan first on: ${PLAN_FIRST.toLowerCase()}` : ''}${unchecked ? '. No checks: KOLONİ does not check this chat’s changes' : ''}`

/**
 * The permission level in the message box's row (0.1.5): its comb and its short name - with Plan first on, " · plan"
 * after it, and " · no checks" where this chat's changes are not checked -; a click opens each level with a line on what
 * it does, Plan first and Check after a change. Esc closes it, the focus back on its button. Where commands run on this
 * machine without asking (`warn`), a warning mark stands on it, and the sentence is its title, its description and a
 * line of its menu.
 */
export function LevelMenu({
  mode,
  onMode,
  planFirst,
  onPlanFirst,
  judge = true,
  onJudge,
  judgeWords = 'off',
  judgeRisky = 'refuse',
  checks,
  warn,
}: Props) {
  const { open, setOpen, close, button, panel } = usePanel()
  const id = useId()
  const level = levelOf(mode)
  const unchecked = checks !== undefined && !checksOn(checks)
  const warnId = warn ? `${id}-warn` : undefined
  return (
    <div className="allow-list composer-level-menu">
      {/* (Read out where it stands, as the line it was, and with the control: not only a hover title.) */}
      {warnId && (
        <span id={warnId} role="note" className="visually-hidden">
          {RUNS_UNASKED}
        </span>
      )}
      <button
        ref={button}
        type="button"
        className="btn btn-small composer-level"
        data-level={mode ?? undefined}
        aria-label={nameOf(mode, planFirst, unchecked)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-describedby={warnId}
        title={titleOf(mode, planFirst, unchecked, warn)}
        onClick={() => (open ? close() : setOpen(true))}
      >
        <Comb cells={level.cells} />
        <span className="composer-level-name">{level.short}</span>
        {warnId && <Warning size={12} weight="fill" className="composer-level-warn" aria-hidden />}
        {planFirst && (
          <>
            {' '}
            <span className="composer-level-plan">· plan</span>
          </>
        )}
        {unchecked && (
          <>
            {' '}
            <span className="composer-level-plan">· no checks</span>
          </>
        )}
      </button>
      {open && (
        <div
          ref={panel}
          tabIndex={-1}
          role="dialog"
          aria-label="Permission level"
          className="allow-list-panel level-panel"
        >
          <div className="kicker">Permission level</div>
          {/* Chosen by a click, Enter or Space only: the arrows move between them (a radio group chose by moving, and
              wrapped round to Full auto). */}
          <div role="menu" aria-label="Permission level" className="level-list" onKeyDown={moveBetween}>
            {MODES.map(m => (
              <button
                key={m}
                type="button"
                role="menuitemradio"
                className="level-row"
                aria-checked={m === mode}
                aria-labelledby={`${id}-${m}`}
                aria-describedby={`${id}-${m}-says`}
                onClick={() => onMode(m)}
              >
                <span className="level-mark" aria-hidden>
                  {m === mode && <Check size={12} />}
                </span>
                <span className="level-words">
                  <span id={`${id}-${m}`} className="level-name">
                    {LEVELS[m].name}
                  </span>
                  <span id={`${id}-${m}-says`} className="level-says">
                    {LEVELS[m].says}
                  </span>
                </span>
              </button>
            ))}
          </div>
          {warnId && <p className="level-says level-warn">{RUNS_UNASKED}</p>}
          <ProjectSwitches id={id} judge={judge} onJudge={onJudge} words={judgeWords} risky={judgeRisky} />
          {onPlanFirst && (
            <>
              <hr className="level-sep" />
              <SwitchRow id={`${id}-plan`} name="Plan first" says={PLAN_FIRST} on={planFirst} onChange={onPlanFirst} />
            </>
          )}
          {checks && <ChecksRow id={id} mode={mode} checks={checks} />}
        </div>
      )}
    </div>
  )
}
