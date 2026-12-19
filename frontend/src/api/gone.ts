// shortcut: what the backend stopped serving in 0.2.1 (the Checked section, KOLONİ's own test runs,
// the named test command, Check by kind of work, the "Use it?" card), typed here as it was served
// and optional, so the page's parts that still read them compile until the frontend half of 0.2.1
// removes them - then this file and its uses in types.ts go.

type CheckedCounts = { failed: number; passed: number; skipped: number; unit: string }
type CheckedLook = { agent_id: string; role: string; said?: string | null; verdict: string | null }

export type CheckedPass = {
  fixers: string[]
  kind: 'check' | 'asked'
  looks: CheckedLook[]
  n: number
  sent: ('fix' | 'ask') | null
  tests: ('passed' | 'failed') | null
  why: string | null
}

export type CheckedRow = {
  command: string | null
  counts?: CheckedCounts | null
  kind: string
  merge_id?: string | null
  offer?: string | null
  question?: string | null
  reason?: ('on_hold' | 'kinds' | 'undone' | 'left_alone') | null
  started_at: string | null
  state: 'passed' | 'failed' | 'running' | 'not_run' | 'timed_out' | 'note'
  text: string
}

export type RunNow = { ci: boolean; command: string; cwd: string; named: boolean; yours: boolean }

export type GoneMessage = { checked?: CheckedRow[] | null; passes?: CheckedPass[] | null }
export type GoneProject = {
  readonly test_runs?: RunNow[]
  tests_found?: { [key: string]: { [key: string]: unknown } }
}
export type GoneSettings = { check_kinds?: { [key: string]: boolean } }
export type GoneCommand = { use_it?: boolean }
