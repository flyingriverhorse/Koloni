import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { AppSettings, Project } from '../api/types'
import { useSettings } from '../state/settings'
import { useApp } from '../state/store'
import { appSettings } from '../test-fixtures'
import { MergedBox, MergedNote, mergedLines } from './MergedNote'

const projects = [
  { id: 'a1', name: 'Skyulf' },
  { id: 'b2', name: 'Demo' },
] as Project[]

const MERGED: AppSettings['merged'] = {
  full_auto_judge: { kept: true, why: 'safer', projects: { a1: true, b2: false } },
  longest_command: { kept: 45, why: 'largest', projects: { a1: 45, b2: 10 } },
  suggest_tier: { kept: 'balanced', why: 'set', projects: { a1: 'balanced', b2: 'fast' } },
  judge_risky: { kept: 'ask', why: 'last used', projects: { a1: 'ask', b2: 'refuse', gone: 'refuse' } },
  // (the old carrier has no field: recorded for going back, never said)
  full_auto_check: { kept: 'ask', why: 'safer', projects: { a1: 'judge', b2: 'ask' } },
}

test('each setting the projects had different values of is one sentence, in §4b’s forms; a deleted project and the carrier are left out', () => {
  expect(mergedLines(MERGED, projects)).toEqual([
    'Full auto’s judge: On — the safer one (Demo had it off).',
    'Longest command (minutes): 45 — the largest set (Demo had 10).',
    'Follow-up tasks from: Balanced tier — set in Skyulf (Demo kept the default): a stronger model after every turn, in every project.',
    'When the judge finds a command risky: Ask me — from Skyulf, the project you used last (Demo had Refuse and go on).',
  ])
})

test('where the project that held the kept value is deleted since, its clause goes - never a sentence with no name in it', () => {
  const gone: AppSettings['merged'] = {
    suggest_tier: { kept: 'balanced', why: 'set', projects: { gone: 'balanced', b2: 'fast' } },
    judge_risky: { kept: 'ask', why: 'last used', projects: { gone: 'ask', b2: 'refuse' } },
  }
  expect(mergedLines(gone, projects)).toEqual([
    'Follow-up tasks from: Balanced tier — the value you set (Demo kept the default): a stronger model after every turn, in every project.',
    'When the judge finds a command risky: Ask me — from the project you used last (Demo had Refuse and go on).',
  ])
})

function shown(over: Partial<AppSettings> = {}) {
  act(() => {
    useSettings.setState({ settings: { ...appSettings, merged: MERGED, ...over } })
    useApp.setState({ projects })
  })
}

test('Settings’ box says them, and what a project with the judge off and a chat with no folder now get, until OK - said once to the server', async () => {
  shown()
  const post = vi
    .spyOn(api, 'post')
    .mockImplementation(async () => ({ ...appSettings, merged: MERGED, merged_seen_at: 't' }) as never)
  const onSeen = vi.fn()
  render(<MergedBox onSeen={onSeen} />)
  const box = screen.getByRole('region', { name: 'Settings merged' })
  expect(box).toHaveTextContent('Full auto’s judge: On — the safer one (Demo had it off).')
  // (On wins where Demo had it off: what that loosens there is said, not hidden - migration 0200's docstring)
  expect(box).toHaveTextContent(
    'In Demo, at Full auto, a delete in the project, git’s throw-away, a stop by name and a push of the feature branch are now the judge’s to decide: its “fine” runs them with no card.',
  )
  expect(box).toHaveTextContent(
    'In Demo, a night’s push may now go on your words without waiting for the morning, once your Judge model’s measurement has passed.',
  )
  expect(box).toHaveTextContent(
    'A chat with no folder follows these too: the Orchestrator answers what it safely can there after 5 minutes, and may open a sub-agent on its role’s own model in your place (such a chat is in no monthly budget) - before, everything there waited for you.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'OK' }))
  expect(post).toHaveBeenCalledTimes(1)
  expect(post).toHaveBeenCalledWith('/settings/merged/seen')
  expect(screen.queryByRole('region', { name: 'Settings merged' })).toBeNull()
  // (where the focus goes: Settings' heading - Settings.test.tsx)
  expect(onSeen).toHaveBeenCalledTimes(1)
})

test('nothing is said where nothing differed, once seen, or with everything waiting while you are away', () => {
  shown({ merged: {} })
  const { rerender } = render(<MergedBox onSeen={vi.fn()} />)
  expect(screen.queryByRole('region', { name: 'Settings merged' })).toBeNull()
  shown({ merged_seen_at: 't' })
  rerender(<MergedBox onSeen={vi.fn()} />)
  expect(screen.queryByRole('region', { name: 'Settings merged' })).toBeNull()
  shown({ when_away: 'waits', merged: { longest_command: MERGED.longest_command } })
  rerender(<MergedBox onSeen={vi.fn()} />)
  expect(screen.getByRole('region', { name: 'Settings merged' })).not.toHaveTextContent('A chat with no folder')
  // (no project had the judge off: nothing of it is said)
  expect(screen.getByRole('region', { name: 'Settings merged' })).not.toHaveTextContent('the judge’s to decide')
})

test('the note on the page says how many differed, and Show opens Settings’ box', async () => {
  shown()
  const onShow = vi.fn()
  render(<MergedNote onShow={onShow} />)
  expect(screen.getByRole('status')).toHaveTextContent(
    'Settings are now the same in every project. 4 had differed - see what was kept.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Show' }))
  expect(onShow).toHaveBeenCalledTimes(1)
  expect(screen.queryByRole('status')).toBeNull()
})
