import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { resetStoreForTests, useApp } from '../state/store'
import { fileChange } from '../test-fixtures'
import { type Changed, WhatChanged } from './WhatChanged'

type Props = Parameters<typeof WhatChanged>[0]

const git = (path: string, over: Partial<Changed> = {}): Changed => ({
  key: path,
  path,
  change: undefined,
  inGit: 'M',
  who: null,
  ...over,
})
/** Each file's diff as git gives it; the diffs asked for. */
let diffs: Record<string, string> = {}
let asked: string[] = []
beforeEach(() => {
  resetStoreForTests()
  diffs = {}
  asked = []
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      observe: () => void
      constructor(seen: (entries: { isIntersecting: boolean }[]) => void) {
        this.observe = () => seen([{ isIntersecting: true }])
      }
      disconnect() {}
    },
  )
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      const path = new URL(url, 'http://app').searchParams.get('path') ?? url
      asked.push(path)
      return new Response(JSON.stringify({ diff: diffs[path] ?? '@@ -1 +1 @@\n-old\n+fresh\n' }), { status: 200 })
    }),
  )
})
afterEach(() => vi.unstubAllGlobals())

function Shown(more: Partial<Props>) {
  const [folds, setFolds] = useState<Record<string, boolean>>({})
  return (
    <WhatChanged
      projectId="p"
      branch={null}
      files={[]}
      git={[]}
      onAgain={null}
      stamp="1"
      readme={null}
      empty={false}
      folds={folds}
      onFolds={setFolds}
      {...more}
    />
  )
}
const file = (path: string) => screen.getByRole('region', { name: path })

test('all that changed, one file under another: the first eight open, the rest read only once opened; the lines are counted once all are read', async () => {
  render(<Shown files={Array.from({ length: 9 }, (_, n) => git(`f${n}.py`))} />)
  await waitFor(() => expect(within(file('f7.py')).getByText('fresh')).toBeInTheDocument())
  expect(within(file('f8.py')).getByRole('button', { name: 'Show f8.py' })).toHaveAttribute('aria-expanded', 'false')
  expect(asked).not.toContain('f8.py')
  expect(screen.getByText('9 files, since the last commit')).toBeInTheDocument()
  await userEvent.click(within(file('f8.py')).getByRole('button', { name: 'Show f8.py' }))
  expect(await screen.findByText('9 files, 9 lines added, 9 removed, since the last commit')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Fold all' }))
  expect(screen.queryByText('fresh')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Open all' }))
  expect(screen.getAllByText('fresh')).toHaveLength(9)
})

test('a file shows sixty lines at most and says how many more; its name opens it, a line’s number opens it there', async () => {
  const lines = Array.from({ length: 70 }, (_, n) => `+x = ${n + 1}`).join('\n')
  diffs['long.py'] = `@@ -0,0 +1,70 @@\n${lines}\n`
  render(<Shown files={[git('long.py', { inGit: 'A' })]} />)
  expect(await screen.findByText(/10 more lines\./)).toBeInTheDocument()
  expect(file('long.py')).toHaveTextContent('x = 60')
  expect(file('long.py')).not.toHaveTextContent('x = 61')
  await userEvent.click(within(file('long.py')).getByRole('button', { name: /12$/ }))
  expect(useApp.getState().filesAt).toMatchObject({ key: 'long.py', lines: { from: 12, to: 12 } })
  await userEvent.click(within(file('long.py')).getByRole('button', { name: /^long\.py/ }))
  expect(useApp.getState().filesAt.lines).toBeUndefined()
})

test('an old proposed change has an author and a diff but no decision', async () => {
  const change = fileChange('f1', 'r1', { path: 'a.py', status: 'proposed', diff: '@@ -1 +1 @@\n-a\n+asks\n' })
  render(<Shown files={[git('a.py', { change, who: 'Coder' }), git('b.py')]} />)
  expect(file('a.py')).toHaveTextContent(/a\.pyCoder, .*changed, \+1 −1/)
  expect(await within(file('b.py')).findByText('Not by an agent')).toBeInTheDocument()
  expect(within(file('b.py')).queryByRole('button', { name: 'Approve' })).toBeNull()
  expect(within(file('a.py')).queryByRole('button', { name: 'Approve' })).toBeNull()
})

test('with no git it is what this chat’s agents changed, and says so; no other branch to look at', async () => {
  const change = fileChange('f1', 'r1', { path: 'a.py', status: 'applied' })
  render(<Shown git={null} files={[git('a.py', { inGit: undefined, change, who: 'Coder' })]} />)
  expect(
    await screen.findByText('1 file, 1 line added, 1 removed, by this chat’s agents. Your own edits are not listed'),
  ).toBeInTheDocument()
  // (as KOLONİ has it on record)
  expect(asked).toEqual(['/api/file-changes/f1/diff'])
  expect(screen.queryByRole('button', { name: 'Look at another branch' })).toBeNull()
})

test('nothing changed: it says so, with the README under it; an empty folder says what to do', () => {
  const { rerender } = render(<Shown readme="README.md" />)
  expect(screen.getByRole('heading', { name: 'Nothing changed' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Look at another branch' })).toBeInTheDocument()
  expect(file('README.md')).toBeInTheDocument()
  rerender(<Shown git={null} empty />)
  expect(screen.getByText(/^This folder is empty\./)).toBeInTheDocument()
})

test('a file of another branch opens as it is on that branch, by its name and at a line', async () => {
  const other = 'refs/heads/other'
  render(<Shown branch={other} files={[git('a.py')]} />)
  const seen = () => [useApp.getState().filesRef, useApp.getState().filesAt.key]
  await userEvent.click(within(file('a.py')).getByRole('button', { name: /^a\.py/ }))
  expect(seen()).toEqual([other, 'a.py'])
  resetStoreForTests()
  await userEvent.click(await within(file('a.py')).findByRole('button', { name: 'Open at line 1' }))
  expect(seen()).toEqual([other, 'a.py'])
})
