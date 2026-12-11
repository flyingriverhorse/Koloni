import { useEffect, useState } from 'react'
import { api, errorText } from '../../api/client'
import type { AppSettings, AppSettingsPatch, Project } from '../../api/types'
import { useApp } from '../../state/store'
import { GUIDE } from '../guide'
import { Hint } from '../Hint'
import { ProjectMap } from '../ProjectMap'
import { useAfterChange, useForget } from './AfterChange'
import { type AppRows, WholeRow } from './AppRows'
import { useCheckKinds } from './CheckKinds'
import { fromOf, Legend, Marked, More, part, Row, Said, useField } from './part'
import { doneSaid } from './said'
import { USUAL } from './usual'

/** When a commit of what was taken is offered, and the rest of that note, which is folded under it. */
const COMMIT_OFFERED =
  'One commit per piece of work. Offered on the card once the changes are in, and only where this folder is the top folder of a git repository.'
const COMMIT_REST =
  'Always your click: never made by itself. It commits only the files taken in from the sub-agent, edited ones too, with your repository’s own name and hooks. Nothing is pushed.'

/**
 * Settings › When the work is done (This project's before 0.1.11; Checks and git before 0.1.10): what KOLONİ checks after
 * a turn that changed code, what runs on a sub-agent's work before it is added (in sight: it runs by itself in Full
 * auto), and whether the work is offered as a git commit; under More, the checks by kind of work and how many of
 * KOLONİ's test runs go at once (The app's Agents before 0.1.11). `project`: the open chat's, whose test commands the
 * words name. (The test command KOLONİ found, the measure command and how a team's finished branch reaches yours are
 * the Project page's: `useTestsAndGit`.)
 */
export function useChecks(settings: AppSettings, rows: AppRows, project: Project | null) {
  const [gitCommit, setGitCommit] = useField(settings.git_commit)
  const after = useAfterChange(settings, project)
  const kinds = useCheckKinds(settings)
  const patch: AppSettingsPatch = {
    ...after.patch,
    ...kinds.patch,
    ...(gitCommit !== settings.git_commit && { git_commit: gitCommit }),
  }
  const now = { ...after.now, git_commit: gitCommit }
  const { testRuns, testWorkers } = rows
  const yours = [kinds.set ? 'Check by kind of work' : null, testRuns.set, testWorkers.set]
  return part(
    patch,
    true,
    <>
      <Said title="When the work is done">{doneSaid(now)}</Said>
      <h3>After a turn that changed code</h3>
      {after.view}
      <h3>When a sub-agent’s work is added</h3>
      {/* (0.1.7: no field - the test files the sub-agent wrote run, each part's runner narrowed to them) */}
      <p className="choice-note" id="own-tests-note">
        Before its work is added, the tests the sub-agent wrote or changed run in its working copy - only those, with
        each part’s test command from the project map narrowed to them; none written: no test before adding, and the
        card says so. KOLONİ’s check at the turn’s end still runs every test. Those tests are the sub-agent’s own code,
        run as every test line is: your command (set on the map) and your CI’s approved lines at every level; one the
        Orchestrator named through Full auto’s judge at Full auto, on its own card below it, and while you are away only
        where it is ordinary work - where one is held, the card says why.
      </p>
      <h3>How the work reaches git</h3>
      <Marked from={fromOf(gitCommit, settings.git_commit, USUAL.git_commit)}>
        <label className="choice">
          {/* Named as it was, by all of its note: a browser leaves a closed hint out of a name, and would add its button’s name to it. */}
          <input
            type="checkbox"
            aria-label={`Save each sub-agent’s work as a git commit ${COMMIT_OFFERED} ${COMMIT_REST}`}
            checked={gitCommit}
            onChange={e => setGitCommit(e.target.checked)}
          />
          <span>
            Save each sub-agent’s work as a git commit
            <span className="choice-note">
              {COMMIT_OFFERED} <Hint doc={GUIDE.settingsChecks}>{COMMIT_REST}</Hint>
            </span>
          </span>
        </label>
      </Marked>
      <More count={3} set={yours.filter(one => one !== null)} bad={testRuns.bad || testWorkers.bad}>
        {kinds.view}
        <WholeRow setting={testRuns} />
        <WholeRow setting={testWorkers} />
      </More>
      <Legend />
    </>,
    { others: [testRuns.other, testWorkers.other] },
  )
}

/**
 * The Project page › Tests and git (0.1.11; This folder and When the work is done before): the project map and its test
 * commands (saved row by row), the test command KOLONİ found, the measure command, and how a team's finished branch
 * reaches yours - with, read once, why a pull request cannot be chosen.
 */
export function useTestsAndGit(project: Project) {
  const forget = useForget(project)
  const measure = useMeasure(project)
  const [finishWay, setFinishWay] = useState(project.finish_way ?? null)
  const [prOff, setPrOff] = useState<string | null | undefined>(undefined)
  useEffect(() => {
    api.get<{ why_not: string | null }>(`/projects/${project.id}/pull-request`).then(
      read => setPrOff(read.why_not),
      err => setPrOff(errorText(err)),
    )
  }, [project.id])
  return part(
    {
      ...forget.patch,
      ...measure.patch,
      ...(finishWay && finishWay !== project.finish_way && { finish_way: finishWay }),
    },
    true,
    <>
      <GitStart project={project} />
      <ProjectMap project={project} />
      {forget.row}
      {measure.row}
      <FinishWay finishWay={finishWay} setFinishWay={setFinishWay} prOff={prOff} saved={project.finish_way ?? null} />
    </>,
  )
}

/**
 * 0.1.14: what KOLONİ said when it made the folder a git repository with its first commit - or why it did not - and,
 * where the folder is in no repository (added before 0.1.14) or is one with no commit, the button that does it.
 */
function GitStart({ project }: { project: Project }) {
  const [said, setSaid] = useState(project.git_start ?? null)
  const [offered, setOffered] = useState(false)
  // Why no first commit is made here, where one is not (something staged, a place KOLONİ does not open).
  const [whyNot, setWhyNot] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // (Asked again after each click: a first commit that failed is offered once more.)
  const [asked, setAsked] = useState(0)
  const at = `/projects/${project.id}/git-start`
  useEffect(() => {
    api.get<{ offered: boolean; why_not: string | null }>(at).then(
      read => {
        setOffered(read.offered === true)
        setWhyNot(read.why_not ?? null)
      },
      () => setOffered(false),
    )
  }, [at, asked])
  async function make() {
    setBusy(true)
    setError(null)
    try {
      const made = await api.post<Project>(at)
      setSaid(made.git_start ?? null)
      setAsked(n => n + 1)
      // (Opened again later, the page reads the project from the store: it says this too.)
      useApp.setState(s => ({ projects: s.projects.map(p => (p.id === made.id ? made : p)) }))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  if (!said && !offered && !whyNot) return null
  return (
    <section aria-label="Git repository" className="field">
      {said && <p className="choice-note">{said}</p>}
      {whyNot && !said && <p className="choice-note">No first commit is made here: {whyNot}.</p>}
      {offered && (
        <>
          <button type="button" className="btn btn-small" disabled={busy} onClick={make}>
            Make this a git repository
          </button>
          <span className="choice-note">
            This folder is not a git repository with a commit yet: KOLONİ runs git init and commits its files as the
            first commit, by its own name, with no hook. Secrets, links, dependency folders and .koloni/ are left
            untracked, and said. Until then its agents work in copies of it.
          </span>
        </>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </section>
  )
}

/** K-evrim's measure command: the last line of its output scores a sub-agent's work, 0-100; empty, none. */
function useMeasure(project: Project) {
  const kept = project.measure_command ?? ''
  const [text, setText] = useState(kept)
  const changed = text.trim() !== kept
  return {
    patch: changed ? { measure_command: text.trim() } : {},
    row: (
      <Row
        label="Measure command"
        htmlFor="measure-command"
        whyId="measure-command-more"
        doc={GUIDE.projectTests}
        from={changed ? 'dirty' : kept ? 'here' : 'usual'}
        why="The last line of its output is a number from 0 to 100: the score of a sub-agent’s work, measured in its working copy. Empty: nothing is measured."
      >
        <input
          id="measure-command"
          className="input mono"
          value={text}
          maxLength={500}
          placeholder="python measure.py"
          aria-describedby="measure-command-more"
          onChange={e => setText(e.target.value)}
        />
      </Row>
    ),
  }
}

/** How a team's finished branch reaches yours; a pull request greyed out with why, where it cannot be one. */
function FinishWay({
  finishWay,
  setFinishWay,
  prOff,
  saved,
}: {
  finishWay: Project['finish_way']
  saved: Project['finish_way']
  setFinishWay: (way: 'merge' | 'pull_request') => void
  prOff: string | null | undefined
}) {
  return (
    <Marked from={fromOf(finishWay, saved, USUAL.finish_way)}>
      <fieldset className="choice" aria-label="How finished work reaches main">
        <legend>How a team’s finished branch reaches yours</legend>
        <label>
          <input
            type="radio"
            name="finish-way"
            checked={finishWay === 'merge'}
            onChange={() => setFinishWay('merge')}
          />{' '}
          Merge here
        </label>{' '}
        <label title={prOff ?? undefined}>
          <input
            type="radio"
            name="finish-way"
            checked={finishWay === 'pull_request'}
            disabled={prOff !== null}
            onChange={() => setFinishWay('pull_request')}
          />{' '}
          Open a pull request
          {prOff && <span className="choice-note"> Not now: {prOff}.</span>}
        </label>
        <span className="choice-note">
          {finishWay === null ? 'Not chosen yet: the first finished branch on a GitHub project asks. ' : ''}A pull
          request lets KOLONİ push this project’s finished <span className="mono">koloni/</span> branches to GitHub and
          open one with gh; it never merges it. Only once your branch is on GitHub: none of your own commits go up with
          it. A pushed branch runs the repository’s own CI (<span className="mono">on: push</span>).
        </span>
      </fieldset>
    </Marked>
  )
}
