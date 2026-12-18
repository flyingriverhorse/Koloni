import { expect, test } from 'vitest'
import type { MergeFile } from '../api/types'
import { worthALook } from './worthALook'

/** K-dikkat-satiri: why a change card's files are worth a look - the reasons, never a score. */

const file = (path: string, over: Partial<MergeFile> = {}): MergeFile => ({
  path,
  kind: 'changed',
  state: 'ready',
  diff: '--- a\n+++ b\n@@ -1 +1 @@\n-a\n+b',
  additions: 1,
  deletions: 1,
  note: null,
  ...over,
})
const why = (...paths: (string | MergeFile)[]) =>
  worthALook(paths.map(p => (typeof p === 'string' ? file(p) : p))).map(look => look.why)

test('no chip by words in a path: auth, token, migration and env files are not marked', () => {
  expect(why('auth/token.ts', 'migrations/0001.sql', '.env.example', 'app/settings.py', 'config/app.yaml')).toEqual([])
})

test('a file that steers agents: an instruction file anywhere, a file under .github/', () => {
  for (const path of ['AGENTS.md', 'docs/CLAUDE.md', 'gemini.md', '.github/workflows/ci.yml', 'web/.github/x.yml']) {
    expect(why(path), path).toEqual(['steers agents'])
  }
  for (const path of ['README.md', 'my-agents.md', 'github/x.yml', 'docs/agents.md.bak']) {
    expect(why(path), path).toEqual([])
  }
})

test('a deleted file, over 300 lines of one, and one with no diff', () => {
  expect(why(file('old.py', { kind: 'deleted' }))).toEqual(['deleted'])
  expect(why(file('big.py', { additions: 250, deletions: 51 }))).toEqual(['over 300 lines'])
  expect(why(file('big.py', { additions: 250, deletions: 50 }))).toEqual([])
  expect(why(file('logo.png', { diff: null, additions: null, deletions: null }))).toEqual([
    'no diff (not text, or over 1 MiB)',
  ])
})

test('only what Take in or Merge takes counts: a file to copy by hand, applied, refused and left-out files are not', () => {
  for (const state of ['conflict', 'merged', 'applied', 'refused', 'left_out'] as const) {
    expect(why(file('.husky/x', { state, kind: 'deleted', diff: null }))).toEqual([])
  }
})

test('a git hook a commit runs: a hook folder or a hook tool’s config, on a branch card and a kept card alike', () => {
  for (const path of [
    '.husky/pre-commit',
    'tools/.githooks/pre-push',
    'web/lefthook.yml',
    '.lintstagedrc.json',
    'web/lint-staged.config.js',
  ]) {
    expect(why(path), path).toEqual(['git hook: runs when you commit'])
  }
  expect(why('.pre-commit-config.yaml')).toEqual(['git hook: runs when you commit'])
  expect(why('src/husky.ts', 'docs/lefthook.yml.md')).toEqual([])
})

test('each reason names its files, in a fixed order; a file can have several', () => {
  expect(
    worthALook([
      file('a.txt'),
      file('.husky/x', { kind: 'deleted' }),
      file('big.py', { additions: 400 }),
      file('b.txt'),
    ]),
  ).toEqual([
    { why: 'git hook: runs when you commit', paths: ['.husky/x'] },
    { why: 'deleted', paths: ['.husky/x'] },
    { why: 'over 300 lines', paths: ['big.py'] },
  ])
})
