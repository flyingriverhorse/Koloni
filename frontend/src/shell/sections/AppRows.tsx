import { type ReactNode, useEffect, useState } from 'react'
import { api, errorText } from '../../api/client'
import type { AnswerLanguage, ExperimentalClis } from '../../api/types'
import { experimentalChanged } from '../../models/experimental'
import { GUIDE, type GuidePlace } from '../guide'
import { LANGUAGES } from '../ProjectSettings'
import { fromOf, Marked, type Other, Row } from './part'

type WholeKey =
  'compact_at' | 'asks_most' | 'max_files' | 'max_mb' | 'stuck_minutes' | 'turn_hours' | 'runs_at_once' | 'workers'

/** One whole-number setting of the app's own, kept at `path` (a flag), as a row of the section that holds it. */
interface Whole {
  path: string
  key: WholeKey
  low: number
  high: number
  /** As a new KOLONİ has it. */
  usual: number
  id: string
  label: string
  /** Its name on its More's button once it is not its default. */
  short: string
  why: string
  doc: GuidePlace
  /** Left empty it is null: no limit. */
  empty?: boolean
}

const TREE_HINT =
  'For every project: knowledge from a repository or a folder stops before it reads more than this. A learning at work keeps what it started with.'

/**
 * The app's whole-number rows (0.1.11: each in the section it belongs to, saved by that section's Save; The app's
 * Agents section before). The ranges: app/agent/limits_mixin.py STUCK_RANGE and CEILING_RANGE, app/toolbox/advisor.py
 * ASKS_RANGE,
 * app/memory/knowledge.py FILES_RANGE and MB_RANGE, app/checked/proof.py TEST_RUNS_RANGE and TEST_WORKERS_RANGE - the
 * source of truth.
 */
const WHOLES = {
  compaction: {
    path: '/compaction',
    key: 'compact_at',
    low: 50,
    high: 95,
    usual: 75,
    id: 'compact-at',
    label: 'Summarise a long context at (%)',
    short: 'Summarise at (%)',
    why: 'For every project: once an agent’s context passes this much of its model’s window, the older part is summarised before its next step.',
    doc: GUIDE.settingsAgentsMore,
  },
  advisorAsks: {
    path: '/advisor/asks',
    key: 'asks_most',
    low: 1,
    high: 100,
    usual: 3,
    id: 'advisor-asks',
    label: 'Advisor asks in one answer, where it is paid per token',
    short: 'Advisor asks per answer',
    why: 'For every project: how many times in one answer the Orchestrator may ask an advisor whose provider is paid per request - an API key; not Claude Code, Codex, Copilot or agy, not a model on this machine, not a key you marked as a plan. An advisor on a subscription is never counted. Empty: no limit.',
    doc: GUIDE.settingsAgentsMore,
    empty: true,
  },
  stuck: {
    path: '/unattended',
    key: 'stuck_minutes',
    low: 5,
    high: 1440,
    usual: 30,
    id: 'stuck-minutes',
    label: 'Stuck after this many minutes with no progress',
    short: 'Stuck after (minutes)',
    why: 'For every project: an agent that works on after the Orchestrator’s answer - one it opened in the background - is told, then stopped, its work kept, once nothing of its work has moved for this long: no file of it changed, no agent it opened finished, no failing command passed. A card waiting for you, a command or a model step under way is not nothing. (An agent below an answer that is still at work: 10 minutes.)',
    doc: GUIDE.settingsLimits,
  },
  ceiling: {
    path: '/unattended',
    key: 'turn_hours',
    low: 1,
    high: 72,
    usual: 8,
    id: 'turn-hours',
    label: 'A background agent runs at most (hours)',
    short: 'Background agent at most (hours)',
    why: 'For every project: an agent that works on after the Orchestrator’s answer is stopped after this many hours however it goes, its work kept - a last resort, and the only clock of a CLI’s agent (it has no idle one); not while a card of it waits for you. Empty: no limit - such an agent then runs until it ends, Stop everything or your provider’s limit stops it.',
    doc: GUIDE.settingsLimits,
    empty: true,
  },
  treeFiles: {
    path: '/knowledge-limits',
    key: 'max_files',
    low: 100,
    high: 1_000_000,
    usual: 50_000,
    id: 'tree-files',
    label: 'Knowledge reads at most (files)',
    short: 'Knowledge reads at most (files)',
    why: TREE_HINT,
    doc: GUIDE.settingsMemoryWeb,
  },
  treeMb: {
    path: '/knowledge-limits',
    key: 'max_mb',
    low: 1,
    high: 10_240,
    usual: 300,
    id: 'tree-mb',
    label: 'Knowledge reads at most (MB)',
    short: 'Knowledge reads at most (MB)',
    why: TREE_HINT,
    doc: GUIDE.settingsMemoryWeb,
  },
  testRuns: {
    path: '/test-load',
    key: 'runs_at_once',
    low: 1,
    high: 4,
    usual: 1,
    id: 'test-runs',
    label: 'KOLONİ’s test runs at once',
    short: 'Test runs at once',
    why: 'For every project: how many of the test runs KOLONİ makes for run_checks go at the same time; the rest wait. More finishes sooner and loads the machine more. Agents’ own commands are not counted.',
    doc: GUIDE.settingsTestRuns,
  },
  testWorkers: {
    path: '/test-load',
    key: 'workers',
    low: 1,
    high: 16,
    usual: 2,
    id: 'test-workers',
    label: 'Test processes per run',
    short: 'Test processes per run',
    why: 'For every project: how many processes one of KOLONİ’s test runs may start, where its runner reads it (pytest-xdist’s -n auto). Agents’ own commands are not limited.',
    doc: GUIDE.settingsTestRuns,
  },
} as const satisfies Record<string, Whole>

/**
 * One whole-number setting of the app's, as the server keeps it (undefined until read) and as typed: `at` is what is
 * sent, undefined for anything else. `set`: its name and value for its More's button, as saved, where that is not its
 * default; `other`: its part of the section's Save.
 */
function useWhole(spec: Whole, failed: (why: string) => void) {
  const [kept, setKept] = useState<number | null | undefined>(undefined)
  const [text, setText] = useState('')
  const { path, key } = spec
  useEffect(() => {
    api.get<Record<string, number | null>>(path).then(
      read => {
        setKept(read[key])
        setText(read[key] === null ? '' : String(read[key]))
      },
      err => failed(`${spec.label} could not be read: ${errorText(err)}`),
    )
  }, [path, key, failed, spec.label])
  const typed = text.trim()
  const value = Number(typed)
  const fits = /^\d+$/.test(typed) && value >= spec.low && value <= spec.high
  const at = spec.empty && typed === '' ? null : fits ? value : undefined
  const bad = kept !== undefined && at === undefined
  const changed = kept !== undefined && at !== kept
  const save = async () => setKept((await api.put<Record<string, number | null>>(path, { [key]: at }))[key])
  return {
    spec,
    kept,
    text,
    setText,
    at,
    bad,
    // (Not read yet: nothing is said of it.)
    set: kept === undefined || kept === spec.usual ? null : `${spec.short} ${kept ?? 'no limit'}`,
    other: { name: spec.label, changed, bad, save } satisfies Other,
  }
}

type WholeSetting = ReturnType<typeof useWhole>

/** A whole-number row's line: its cell, its input, its why behind ⓘ, and what it takes where what is typed is not that;
 *  `also`, said under it. */
export function WholeRow({ setting, also }: { setting: WholeSetting; also?: ReactNode }) {
  const { spec } = setting
  const placeholder = spec.empty ? 'No limit' : undefined
  return (
    <Row
      label={spec.label}
      htmlFor={spec.id}
      whyId={`${spec.id}-more`}
      doc={spec.doc}
      why={spec.why}
      from={setting.kept === undefined ? null : setting.bad ? 'dirty' : fromOf(setting.at, setting.kept, spec.usual)}
      warn={
        <>
          {setting.bad && (
            <span className="choice-note">
              A whole number from {spec.low} to {spec.high}
              {placeholder && ', or empty'}.
            </span>
          )}
          {also}
        </>
      }
    >
      <input
        id={spec.id}
        className="input mono set-short"
        inputMode="numeric"
        value={setting.text}
        placeholder={placeholder}
        disabled={setting.kept === undefined}
        aria-invalid={setting.bad || undefined}
        aria-describedby={`${spec.id}-more`}
        onChange={e => setting.setText(e.target.value)}
      />
    </Row>
  )
}

/**
 * The app's rows kept by endpoints of their own (0.1.11: one hook for the whole page, called once, its rows handed to
 * the sections that hold them - each saved by that section's Save): Answer in and the whole numbers. `error`: why one
 * could not be read.
 */
export function useAppRows() {
  const [error, setError] = useState<string | null>(null)
  const answerIn = useAnswerIn(setError)
  const compaction = useWhole(WHOLES.compaction, setError)
  const advisorAsks = useWhole(WHOLES.advisorAsks, setError)
  const stuck = useWhole(WHOLES.stuck, setError)
  const ceiling = useWhole(WHOLES.ceiling, setError)
  const treeFiles = useWhole(WHOLES.treeFiles, setError)
  const treeMb = useWhole(WHOLES.treeMb, setError)
  const testRuns = useWhole(WHOLES.testRuns, setError)
  const testWorkers = useWhole(WHOLES.testWorkers, setError)
  return { error, answerIn, compaction, advisorAsks, stuck, ceiling, treeFiles, treeMb, testRuns, testWorkers }
}

export type AppRows = ReturnType<typeof useAppRows>

/** "Answer in" as it is sent: spaces once between its words, "auto" in any case as ''. */
const tidied = (text: string) => (/^auto$/i.test(text.trim()) ? '' : text.trim().replace(/ +/g, ' '))
/** Auto (''), or a language's name: at most 40 letters, spaces and hyphens. */
const isLanguage = (sent: string) => sent === '' || (sent.length <= 40 && /^\p{L}+(?:[ -]\p{L}+)*$/u.test(sent))

/** The app's Answer in: as the server keeps it (undefined until read) and as typed, '' Auto - tidied as it is sent, a
 *  language's name only: it goes into every agent's brief. `now`: what the section's sentence says, once read. */
function useAnswerIn(failed: (why: string) => void) {
  const [kept, setKept] = useState<string | undefined>(undefined)
  const [text, setText] = useState('')
  useEffect(() => {
    api.get<AnswerLanguage>('/answer-in').then(
      read => {
        setKept(read.answer_in ?? '')
        setText(read.answer_in ?? '')
      },
      err => failed(`Answer in could not be read: ${errorText(err)}`),
    )
  }, [failed])
  const sent = tidied(text)
  const valid = isLanguage(sent)
  const changed = kept !== undefined && sent !== kept
  const save = async () =>
    setKept((await api.put<AnswerLanguage>('/answer-in', { answer_in: sent || null })).answer_in ?? '')
  return {
    now: kept === undefined ? undefined : sent,
    other: { name: 'Answer in', changed, bad: !valid, save } satisfies Other,
    row: (
      <Row
        label="Answer in"
        htmlFor="answer-in"
        whyId="answer-in-more"
        doc={GUIDE.settingsAgents}
        why="The language the agents write in, in every project. Auto: the language you write in. KOLONİ’s own screens stay in English."
        from={kept === undefined ? null : !valid ? 'dirty' : fromOf(sent, kept, '')}
        warn={!valid && <span className="choice-note">A language’s name: at most 40 letters, spaces and hyphens.</span>}
      >
        <input
          id="answer-in"
          className="input"
          list="answer-in-languages"
          value={text}
          placeholder="Auto"
          disabled={kept === undefined}
          aria-invalid={!valid || undefined}
          aria-describedby="answer-in-more"
          onChange={e => setText(e.target.value)}
        />
        <datalist id="answer-in-languages">
          {LANGUAGES.map(name => (
            <option key={name} value={name} />
          ))}
        </datalist>
      </Row>
    ),
  }
}

/** Settings › How agents work › More: whether the Models page offers what is experimental (0.1.8: agy; 0.1.10: a CLI
 *  run Native) - kept as it is changed. `set`: said on More's button while it is on. */
export function useExperimental() {
  const [show, setShow] = useState<boolean | undefined>(undefined)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    api.get<ExperimentalClis>('/experimental-clis').then(
      read => setShow(read.show),
      err => setError(errorText(err)),
    )
  }, [])
  async function change(on: boolean) {
    setError(null)
    try {
      const saved = (await api.put<ExperimentalClis>('/experimental-clis', { show: on })).show
      setShow(saved)
      experimentalChanged(saved)
    } catch (err) {
      setError(errorText(err))
    }
  }
  return {
    set: show ? 'Experimental features shown' : null,
    view: (
      <div className="settings-app-form">
        <Marked from={show === undefined ? null : fromOf(show, show, false)}>
          <label className="choice">
            <input
              type="checkbox"
              checked={show ?? false}
              disabled={show === undefined}
              onChange={e => void change(e.target.checked)}
            />
            <span>
              Show experimental features
              <span className="choice-note">
                Kept as you change it. Offers agy, and Native (a CLI with its own tools), under Experimental on the
                Models page: they are less measured than the rest. A provider already set up so works either way, tagged
                Experimental.
              </span>
            </span>
          </label>
        </Marked>
        {error && (
          <p role="alert" className="alert">
            {error}
          </p>
        )}
      </div>
    ),
  }
}
