import type { AppSettings, Project } from '../../api/types'
import { whose } from './FoundTests'

/** A project's test runs; none (a chat with no folder): the Orchestrator names one. */
type Testing = Partial<Pick<Project, 'tests_found' | 'test_runs'>>
type Run = Project['test_runs'][number]

/** Where none is known yet: the Orchestrator is asked for one (slice 3a). */
export const FINDS_ONE = 'the test command the Orchestrator names'
/** Slice 3a: the Orchestrator said the project has no tests (Project page › Tests and git: Forget it takes it back). */
export const NO_TESTS = 'no tests (the Orchestrator says the project has none)'
/** Slice 3b: nothing else runs, and you turned down the command the Orchestrator named (Not this on its card). */
export const TURNED_DOWN = 'no tests (you turned down the command the Orchestrator named)'

/** Whose a run is, as Checked says it: yours unsaid, an approved CI line's, else who kept it. */
const by = (run: Run) => (run.ci ? ' (from CI)' : run.yours ? '' : ` (${whose(run.named ? 'orchestrator' : '')})`)

/**
 * The test command(s) the end check runs now, as the server says (`test_runs`: the one list, `proof.test_runs`) - the CI
 * lines you approved alone, else each part's command you set on the project map, then what the Orchestrator named for
 * any other folder; none: it names one, or it said there are none (its "no tests" kept). `where`: with each folder, and
 * whose it is.
 */
export function testsRun(project: Testing, where = true): string {
  const runs = (project.test_runs ?? []).map(run =>
    where ? `${run.command} in ${run.cwd === '.' ? './' : `${run.cwd}/`}${by(run)}` : run.command,
  )
  if (!runs.length && Object.values(project.tests_found ?? {}).some(one => !one.command)) return NO_TESTS
  if (!runs.length && Object.values(project.tests_found ?? {}).some(one => one.refused)) return TURNED_DOWN
  return runs.length ? runs.join(', ') : FINDS_ONE
}

const times = (n: number) => `${n} time${n === 1 ? '' : 's'}`
/** k-canli-016: how far failing work goes back - until it passes (null, the default), or up to a number of times. */
const goesBack = (rounds: number | null) =>
  rounds === null ? 'until it passes, while each round makes progress' : `up to ${times(rounds)}`

/** How long a turn you watch waits for its tests, in seconds: the whole suite before it goes on after the answer
 *  (`proof_later_mixin.DETACH_SECONDS`), all of them where the work is in its own copy (`proof_mixin.END_WAIT_SECONDS`),
 *  and the last run of a whole suite the answer still waits for after related tests (`SHORT_SUITE_SECONDS`).
 *  tests/test_proof_background_scenarios.py keeps them the server's. */
export const WAITS = { detach: 60, copy: 120, short: 30 }
const minutes = (seconds: number) =>
  seconds === 60 ? '1 minute' : seconds % 60 ? `${seconds} seconds` : `${seconds / 60} minutes`

/** Settings › When the work is done › After a change: what it does now, with the open chat's project's test
 *  commands - live as the choice and Fix rounds change. */
export function afterChangeSaid(
  project: Testing & Pick<AppSettings, 'review_lines' | 'review_files'>,
  after: AppSettings['after_change'],
  fix: number | null,
  stronger = true,
): string {
  if (after === 'nothing') return 'Nothing is tested or reviewed; each answer says Not checked.'
  const review =
    after === 'check'
      ? `; in a chat you start, the Orchestrator is told to have a big or security-touching change read by a Reviewer of its own; in a recipe’s or a plan’s turn, a change over ${project.review_lines} lines or ${project.review_files} files, or one touching sign-in, secrets or commands, is read by KOLONİ’s Reviewer (one more model request)`
      : '; no review'
  const back = `Failing work goes back ${goesBack(fix)}${stronger ? ', then to a stronger model' : ''}.`
  // (slice 3a review: no tests has no related tests, no suite and no wait to say)
  const none = {
    [NO_TESTS]: 'the Orchestrator says the project has none',
    [TURNED_DOWN]: 'you turned down the command the Orchestrator named',
  }[testsRun(project)]
  if (none) return `Runs no tests: ${none} (Project page › Tests and git: Forget it takes that back)${review}. ${back}`
  return `Runs ${testsRun(project)}, related tests first, the whole suite in the background${review}. A turn you watch waits for the related tests, and for a whole suite whose last run here took at most ${minutes(WAITS.short)} (with no related tests, at most ${minutes(WAITS.detach)} for the whole suite; in its own working copy, at most ${minutes(WAITS.copy)} for them all). ${back}`
}

/** The permission menu's switch, of what runs: "runs <command> after each change, and the Orchestrator is told to have big or security changes read by a Reviewer. Failing work goes back to be fixed, until it passes …" (or "up to N times"). */
export function runsSaid(command: string, review: boolean, rounds: number | null): string {
  return `runs ${command} after each change${review ? ', and the Orchestrator is told to have big or security changes read by a Reviewer' : ''}. Failing work goes back to be fixed, ${goesBack(rounds)}.`
}
