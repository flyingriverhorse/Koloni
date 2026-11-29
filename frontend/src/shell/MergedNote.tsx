import { useState } from 'react'
import { errorText } from '../api/client'
import type { AppSettings, MergedLine, Project } from '../api/types'
import { mergedSeen, useSettings } from '../state/settings'
import { useApp } from '../state/store'
import { LEAD_WORK, OPENING, WHEN_AWAY } from './sections/Agents'

type Value = MergedLine['kept']

/** Each setting migration 0200 may have merged, by the name Settings gives it, and its values in words. (Its old carrier
 *  `full_auto_check` is never said: it has no field.) */
const SAID: Partial<Record<keyof AppSettings, [name: string, words: (value: Value) => string]>> = {
  lead_work: ['Who changes the files', value => named(LEAD_WORK, value)],
  suggest_tasks: ['Suggest follow-up tasks after each turn', onOff],
  suggest_tier: ['Follow-up tasks from', value => `${String(value).replace(/^./, c => c.toUpperCase())} tier`],
  full_auto_judge: ['Full auto’s judge', onOff],
  judge_words: ['It also lets a delete or a push run when a line you saved names it', onOff],
  judge_risky: ['When the judge finds a command risky', value => (value === 'ask' ? 'Ask me' : 'Refuse and go on')],
  when_away: ['When you’re away', value => named(WHEN_AWAY, value)],
  away_minutes: ['When you’re away, after (minutes)', String],
  spawn_approval: ['Opening a sub-agent', value => named(OPENING, value)],
  disposable_deletes: ['Agents may delete what is disposable without asking', onOff],
  longest_command: ['Longest command (minutes)', String],
  hide_secrets: ['Hide secret files from commands', onOff],
  canary: ['Planted test key (canary)', onOff],
}

function onOff(value: Value) {
  return value ? 'On' : 'Off'
}
function named(list: readonly (readonly [string, string, ...unknown[]])[], value: Value) {
  return list.find(([key]) => key === value)?.[1] ?? String(value)
}
/** A value as "had …" says it: a switch "had it off", anything else by its words. */
const had = (words: (value: Value) => string, value: Value) =>
  words === onOff ? `had it ${value ? 'on' : 'off'}` : `had ${words(value)}`
const listed = (names: string[]) => names.join(', ')

/** What a costly value runs, in sight beside it (§4a): the Scout's stronger tiers. */
const COST: Partial<Record<keyof AppSettings, (value: Value) => string>> = {
  suggest_tier: value => (value === 'fast' ? '' : ': a stronger model after every turn, in every project'),
}

/** One sentence for each setting the projects had different values of (§4b): what was kept, why, and what each project
 *  that had another value had - a project deleted since is left out. */
export function mergedLines(merged: AppSettings['merged'], projects: Project[]): string[] {
  const name = (id: string) => projects.find(p => p.id === id)?.name
  return Object.entries(merged).flatMap(([key, line]) => {
    const said = SAID[key as keyof AppSettings]
    if (!said || !line) return []
    const [label, words] = said
    const others = Object.entries(line.projects).filter(([id, value]) => value !== line.kept && name(id))
    const holders = Object.entries(line.projects)
      .filter(([id, value]) => value === line.kept && name(id))
      .map(([id]) => name(id)!)
    const before = others.map(([id, value]) => `${name(id)} ${had(words, value)}`)
    const why = {
      safer: 'the safer one',
      largest: 'the largest set',
      smallest: 'the smallest set',
      'added up': 'your projects’ values added up',
      // (Where the project that had it is deleted since, it is not named: the clause goes.)
      set: holders.length ? `set in ${listed(holders)}` : 'the value you set',
      'last used': holders.length
        ? `from ${listed(holders)}, the project you used last`
        : 'from the project you used last',
    }[line.why]
    const kept =
      line.why === 'set' && others.length ? ` (${listed(others.map(([id]) => name(id)!))} kept the default)` : ''
    const shown = line.why === 'set' ? kept : before.length ? ` (${listed(before)})` : ''
    const cost = COST[key as keyof AppSettings]?.(line.kept) ?? ''
    return [`${label}: ${words(line.kept)} — ${why}${shown}${cost}.`]
  })
}

/** The lines said beside them (Q4, Q5): what a project that had the judge off and a chat with no folder now get. */
function alsoSaid(settings: AppSettings, projects: Project[]): string[] {
  const judge = settings.merged.full_auto_judge
  const off = Object.entries(judge?.projects ?? {})
    .filter(([, value]) => value === false)
    .map(([id]) => projects.find(p => p.id === id)?.name)
    .filter(Boolean)
  return [
    ...(judge?.kept && off.length
      ? [
          // (On wins: there those lines were the list's cards - the user's decision, said rather than hidden.)
          `In ${listed(off as string[])}, at Full auto, a delete in the project, git’s throw-away, a stop by name and a push of the feature branch are now the judge’s to decide: its “fine” runs them with no card.`,
          `In ${listed(off as string[])}, a night’s push may now go on your words without waiting for the morning, once your Judge model’s measurement has passed.`,
        ]
      : []),
    ...(settings.when_away === 'lead'
      ? [
          `A chat with no folder follows these too: the Orchestrator answers what it safely can there after ${settings.away_minutes} minutes, and may open a sub-agent on its role’s own model in your place (such a chat is in no monthly budget) - before, everything there waited for you.`,
        ]
      : []),
  ]
}

/** Whether there is anything to say, not yet seen. */
export const mergedToSay = (settings: AppSettings | null): settings is AppSettings =>
  !!settings && !settings.merged_seen_at && Object.keys(settings.merged).some(key => key in SAID)

/**
 * Settings' box at its top (0.1.11, §4b): where the projects had different values, what was kept and why, one sentence
 * each, until OK - which says so to the server once; shown on every level. `onSeen`: after OK, the box gone - where the
 * focus goes, not lost with its button.
 */
export function MergedBox({ onSeen }: { onSeen: () => void }) {
  const settings = useSettings(s => s.settings)
  const projects = useApp(s => s.projects)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  if (!mergedToSay(settings)) return null
  const ok = async () => {
    setBusy(true)
    setError(null)
    try {
      await mergedSeen()
      onSeen()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="settings-merged" aria-label="Settings merged">
      <p>Settings are now one set, for every project and chat. Where your projects had different values:</p>
      <ul>
        {[...mergedLines(settings.merged, projects), ...alsoSaid(settings, projects)].map(line => (
          <li key={line}>{line}</li>
        ))}
      </ul>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <button type="button" className="btn btn-small" disabled={busy} onClick={() => void ok()}>
        OK
      </button>
    </section>
  )
}

/** The note on the first opening (§4b): said while the box is not seen, with the way to it. */
export function MergedNote({ onShow }: { onShow: () => void }) {
  const settings = useSettings(s => s.settings)
  const projects = useApp(s => s.projects)
  const [hidden, setHidden] = useState(false)
  if (hidden || !mergedToSay(settings)) return null
  const n = mergedLines(settings.merged, projects).length
  return (
    <div role="status" className="toast settings-merged-note">
      <span>
        Settings are now the same in every project. {n === 1 ? '1 had' : `${n} had`} differed - see what was kept.
      </span>
      <button
        type="button"
        className="btn btn-small"
        onClick={() => {
          setHidden(true)
          onShow()
        }}
      >
        Show
      </button>
    </div>
  )
}
