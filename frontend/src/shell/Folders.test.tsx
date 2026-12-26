import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Folders, Project } from '../api/types'
import { useApp } from '../state/store'
import { OpenedSettings } from '../test-settings'

const project: Project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:\\work\\demo',
  created_at: 't',
  measure_command: null,
  test_commands: {},
  memory_links: [],
  also_in: [],
  read_in: ['D:\\notes'],
  pass_env: null,
  held_env: [],
  koloni: { rules_kept: false, rules: null, broken: [] },
}
const shared: Folders = { never: [{ path: 'C:\\Users\\me\\.ssh', why: "it holds the user's settings and secrets" }] }

beforeEach(() => {
  useApp.setState({ projects: [project] })
  vi.spyOn(api, 'get').mockImplementation(
    path =>
      // (the map is beside the folders since tek-ev: none here)
      (path.endsWith('/map')
        ? Promise.reject(new Error('no map'))
        : Promise.resolve(
            path === '/folders'
              ? shared
              : path.endsWith('/others-instructions')
                ? { paths: [], more: 0, partial: false }
                : path === '/answer-in'
                  ? { answer_in: null }
                  : path === '/storage'
                    ? { db_mb: null, backups_mb: null, copies_mb: null, logs_mb: null }
                    : path.startsWith('/') && !path.startsWith('/projects')
                      ? {}
                      : [],
          )) as never,
  )
})
afterEach(() => vi.restoreAllMocks())

test('the places never opened are The app’s, shown with why (Your data); a new chat’s other folders are This project’s, with what a CLI is given of them', async () => {
  render(<OpenedSettings folder={project} />)
  act(() => useApp.getState().askSettings('data'))
  await userEvent.click(await screen.findByRole('button', { name: /never open \(1\)$/ }))
  const never = screen.getByRole('list', { name: 'Always blocked' })
  expect(within(never).getByRole('listitem')).toHaveTextContent(
    "C:\\Users\\me\\.ssh - it holds the user's settings and secrets",
  )
  const data = within(screen.getByRole('region', { name: 'Your data' }))
  expect(data.queryByText('In every project')).not.toBeInTheDocument()
  expect(data.queryByText('In this project')).not.toBeInTheDocument()
  // (New chats start with: on the Project page since 0.1.11, asked for as ⚙ beside the folder button asks)
  act(() => useApp.getState().askSettings('project'))
  expect(
    within(screen.getByRole('list', { name: 'New chats’ other folders' })).getByRole('listitem'),
  ).toHaveTextContent('D:\\notes read only')
  // (0.2.1: Native is on the CLI's own check; Copilot's session is handed no folder, agy's only at Full auto)
  expect(screen.getByText(/handed a folder to Read/)).toHaveTextContent(
    'A CLI run as a session uses these with KOLONİ’s tools, as set here. Run Native, it is told of them, and its own check, not KOLONİ, holds it to them: Claude Code is handed the read and write ones, Codex and agy too at Full auto, Copilot none; no CLI is handed a folder to Read, nor any folder on a branch of its own. At Full access nothing holds a Native CLI to them.',
  )
})
