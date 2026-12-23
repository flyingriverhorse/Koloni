import { Check, Warning } from '@phosphor-icons/react'
import { type KeyboardEvent, useId } from 'react'
import type { PermissionMode } from '../api/types'
import { useConfirm } from '../shell/Confirm'
import { GUIDE } from '../shell/guide'
import { usePanel } from '../shell/usePanel'
import { useSettings } from '../state/settings'
import {
  confirmFullAccess,
  ELEVATED_SAID,
  FULL_ACCESS_CONFIRM,
  fullAccessConfirmed,
  LEVELS,
  levelOf,
  PLAN_FIRST,
  type PlanFirst,
  RUNS_UNASKED,
} from './levels'

const MODES = Object.keys(LEVELS) as PermissionMode[]
const PLANS = Object.keys(PLAN_FIRST) as PlanFirst[]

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

/** How far the agents may go, as comb cells: one filled for Full auto, both for Full access. Drawn only. */
function Comb({ cells }: { cells: number }) {
  return (
    <svg className="comb" width="22" height="14" viewBox="0 0 22 14" aria-hidden>
      {[5, 17].map((x, i) => (
        <polygon key={x} points={cell(x)} data-cell={i < cells ? 'on' : 'off'} />
      ))}
    </svg>
  )
}

interface Props {
  /** null: not known yet (before the first chat, Settings not read). */
  mode: PermissionMode | null
  onMode: (mode: PermissionMode) => void
  planFirst: PlanFirst
  /** Choose Off, Plan first or Spec and plan; without it there is no conversation to set it on. */
  onPlanFirst?: (to: PlanFirst) => void
  /** 0.1.9: Full auto's judge, the app's (0.1.11: every project's) - and its setter, none in a plain chat. */
  judge?: boolean
  onJudge?: (on: boolean) => void
  /** Who looks at Full auto, where the chat's model is a CLI run Native on its own check (`whoLooks`). */
  ownCheck?: string
  /** Full auto: commands run on this machine without asking - a mark on the control, and said in
   *  its title, to a screen reader, and in its menu (0.1.11; it was a line of its own over the message box). */
  warn?: boolean
}

const JUDGE =
  'Before a command runs at Full auto, a small model looks at it first: one that looks risky is refused, and its row says why - ask again in your own words to have it run'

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

/** Under the levels, the switch at Full auto: the judge (0.1.9) - the app's since 0.1.11, so it says it changes every
 *  project; none without its setter (a plain chat). */
function ProjectSwitches(p: { id: string; judge: boolean; onJudge?: (on: boolean) => void }) {
  if (!p.onJudge) return null
  return (
    <SwitchRow
      id={`${p.id}-judge`}
      name="Full auto’s judge"
      says={`${JUDGE}. On or off, in every project.`}
      on={p.judge}
      onChange={p.onJudge}
    />
  )
}

/** One choice of a menu here: its name and what it does. */
function ChoiceRow(p: {
  id: string
  name: string
  says: string
  chosen: boolean
  level?: PermissionMode
  shut?: boolean
  onPick: () => void
}) {
  return (
    <button
      type="button"
      role="menuitemradio"
      className="level-row"
      data-level={p.level}
      aria-checked={p.chosen}
      aria-disabled={p.shut || undefined}
      aria-labelledby={p.id}
      aria-describedby={`${p.id}-says`}
      onClick={() => p.shut || p.onPick()}
    >
      <span className="level-mark" aria-hidden>
        {p.chosen && <Check size={12} />}
      </span>
      <span className="level-words">
        <span id={p.id} className="level-name">
          {p.name}
        </span>
        <span id={`${p.id}-says`} className="level-says">
          {p.says}
        </span>
      </span>
    </button>
  )
}

/** One level of the menu: Full access is not offered where KOLONİ runs elevated (but to leave it). */
function LevelRow(p: {
  id: string
  m: PermissionMode
  mode: PermissionMode | null
  elevated: boolean
  onPick: (m: PermissionMode) => void
}) {
  const { m, mode } = p
  const shut = p.elevated && m === 'full_access' && m !== mode
  return (
    <ChoiceRow
      id={`${p.id}-${m}`}
      name={LEVELS[m].name}
      says={shut ? ELEVATED_SAID : LEVELS[m].says}
      chosen={m === mode}
      level={m}
      shut={shut}
      onPick={() => p.onPick(m)}
    />
  )
}

/** Whether the work is agreed on first: Off, Plan first or Spec and plan. */
function PlanRows(p: { id: string; planFirst: PlanFirst; onPlanFirst: (to: PlanFirst) => void }) {
  return (
    <>
      <hr className="level-sep" />
      <div className="kicker">Before the work starts</div>
      <div role="menu" aria-label="Before the work starts" className="level-list" onKeyDown={moveBetween}>
        {PLANS.map(one => (
          <ChoiceRow
            key={one}
            id={`${p.id}-plan-${one}`}
            name={PLAN_FIRST[one].name}
            says={PLAN_FIRST[one].says}
            chosen={one === p.planFirst}
            onPick={() => p.onPlanFirst(one)}
          />
        ))}
      </div>
    </>
  )
}

/** The control's name: its level, and what is on beside it. */
const nameOf = (mode: PermissionMode | null, planFirst: PlanFirst) =>
  `Permission level: ${levelOf(mode).name}${planFirst === 'off' ? '' : `, ${PLAN_FIRST[planFirst].name} on`}`

/** The control's title: that commands run unasked first, where they do; then its level and Plan first. */
const titleOf = (mode: PermissionMode | null, planFirst: PlanFirst, warn?: boolean) => {
  const { name, says } = PLAN_FIRST[planFirst]
  const plan = planFirst === 'off' ? '' : `. ${name} on: ${says[0].toLowerCase()}${says.slice(1)}`
  return `${warn ? `${RUNS_UNASKED} ` : ''}${levelOf(mode).name}: ${levelOf(mode).says}${plan}`
}

/**
 * The permission level in the message box's row (0.1.5): its comb and its short name - with Plan first on, " · plan"
 * after it, with Spec and plan " · spec" -; a click opens each level with a line on what it does, and those two (0.2.0: the chat's own Test and review
 * changes is gone - whether to run the checks is the Orchestrator's). Esc closes it, the focus back on its button. Where
 * commands run on this machine without asking (`warn`), a warning mark stands on it, and the sentence is its title, its
 * description and a line of its menu.
 */
export function LevelMenu({ mode, onMode, planFirst, onPlanFirst, judge = true, onJudge, ownCheck, warn }: Props) {
  const { open, setOpen, close, button, panel } = usePanel()
  const id = useId()
  const level = levelOf(mode)
  const elevated = useSettings(s => s.settings?.elevated ?? false)
  const confirm = useConfirm()
  // (Full access the first time in this browser: its one-time confirm, which promises no wall)
  const pick = (m: PermissionMode) =>
    m === 'full_access' && m !== mode && !fullAccessConfirmed()
      ? confirm.ask(
          FULL_ACCESS_CONFIRM,
          'Use Full access',
          () => {
            confirmFullAccess()
            onMode(m)
          },
          'Keep Full auto',
        )
      : onMode(m)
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
        aria-label={nameOf(mode, planFirst)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-describedby={warnId}
        title={titleOf(mode, planFirst, warn)}
        onClick={() => (open ? close() : setOpen(true))}
      >
        <Comb cells={level.cells} />
        <span className="composer-level-name">{level.short}</span>
        {warnId && <Warning size={12} weight="fill" className="composer-level-warn" aria-hidden />}
        {planFirst !== 'off' && (
          <>
            {' '}
            <span className="composer-level-plan">· {PLAN_FIRST[planFirst].short}</span>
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
              <LevelRow key={m} id={id} m={m} mode={mode} elevated={elevated} onPick={pick} />
            ))}
          </div>
          <a className="hint-more" href={`/guide/${GUIDE.permissionLevels}`} target="_blank" rel="noopener noreferrer">
            What agents may do →
          </a>
          {confirm.shown()}
          {warnId && <p className="level-says level-warn">{RUNS_UNASKED}</p>}
          {/* (who looks at Full auto: KOLONİ's judge, or the CLI's own check - at Full access nobody does) */}
          {ownCheck && mode !== 'full_access' && <p className="level-says level-who">{ownCheck}</p>}
          {mode !== 'full_access' && <ProjectSwitches id={id} judge={judge} onJudge={onJudge} />}
          {onPlanFirst && <PlanRows id={id} planFirst={planFirst} onPlanFirst={onPlanFirst} />}
        </div>
      )}
    </div>
  )
}
