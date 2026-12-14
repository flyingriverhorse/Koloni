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
 * The test command(s) run_checks runs now, as the server says (`test_runs`: the one list, `proof.test_runs`) - the CI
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

/** Settings › When the work is done › After a change: what it does now, with the open chat's project's test
 *  commands - live as the choice changes. Nothing is checked by itself after an answer (0.2.0): run_checks, when the
 *  Orchestrator calls it, runs them and only measures. */
export function afterChangeSaid(project: Testing, after: AppSettings['after_change']): string {
  if (after === 'nothing') return 'Nothing is tested or reviewed; each answer says Not checked.'
  const review =
    after === 'check'
      ? '; the Orchestrator is told to have a big or security-touching change read by a Reviewer of its own'
      : '; no review'
  // (slice 3a review: no tests has no command to say)
  const none = {
    [NO_TESTS]: 'the Orchestrator says the project has none',
    [TURNED_DOWN]: 'you turned down the command the Orchestrator named',
  }[testsRun(project)]
  if (none) return `Runs no tests: ${none} (Project page › Tests and git: Forget it takes that back)${review}.`
  return `When the Orchestrator calls run_checks it runs ${testsRun(project)}, and only measures: nothing is held back${review}.`
}

/** The permission menu's switch, of what runs: "run_checks runs <command> when the Orchestrator calls it, and the Orchestrator is told to have big or security changes read by a Reviewer." */
export function runsSaid(command: string, review: boolean): string {
  return `run_checks runs ${command} when the Orchestrator calls it${review ? ', and the Orchestrator is told to have big or security changes read by a Reviewer' : ''}.`
}
