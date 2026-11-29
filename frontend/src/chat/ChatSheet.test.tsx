import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { AllowedCommand, Project, Team } from '../api/types'
import { useApp } from '../state/store'
import { conversation, convState } from '../test-fixtures'
import { ChatSheet } from './ChatSheet'

const project = { id: 'p', name: 'shop-api', exec_location: 'host', docker_image: null } as unknown as Project
const team = { id: 't1', name: 'Backend' } as Team
const rule = { id: 'r1', conversation_id: 'c', prefix: 'npm test', danger: '', created_at: 't' } as AllowedCommand

afterEach(() => {
  useApp.setState({ conv: null, projects: [], teams: [], settingsAsked: null })
  vi.restoreAllMocks()
})

function open(over: Partial<typeof conversation> = {}) {
  useApp.setState({
    conv: convState({
      conversation: {
        ...conversation,
        teams_mode: 'manual',
        teams: [{ team_id: 't1', recipe_id: null, no_recipe: false }] as never,
        also_in: ['D:/lib'],
        ...over,
      },
      allowedCommands: [rule],
    }),
    projects: [project],
    teams: [team],
    settingsAsked: null,
  })
}

test('the sheet holds this chat’s own settings - teams, folders, page scripts, what runs without asking - and one line: everything else is in Settings (0.1.11)', async () => {
  open()
  const setPageScripts = vi.spyOn(useApp.getState(), 'setPageScripts').mockResolvedValue()
  useApp.setState({ setPageScripts })
  render(<ChatSheet />)
  // Its level, Plan first and model are under the message box itself: not said again in the sheet.
  expect(screen.queryByText('Under the message box')).toBeNull()
  expect(screen.getByText('Manual: Backend')).toBeInTheDocument()
  expect(screen.getByText('shop-api · the whole project · and 1 more')).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Page scripts'), 'Always run in this chat')
  expect(setPageScripts).toHaveBeenCalledWith(true)
  // (Not over a canvas here: no Teams button to press, so where it is is said.)
  expect(screen.getByText('Set with the Teams button over the canvas.')).toBeInTheDocument()
  // Nothing of Settings is said again here: it is the same in every chat - one line, and the way there.
  expect(screen.queryByRole('region')).toBeNull()
  expect(screen.queryByText('Who changes the files')).toBeNull()
  expect(screen.getByText(/^Everything else is in/)).toHaveTextContent('Everything else is in Settings.')
  // Each link asks Settings for its place: what runs without asking (the Project page's), Settings' first section.
  for (const [name, place] of [
    ['1 run without asking →', 'rules'],
    ['Settings', 'agents'],
  ] as const) {
    await userEvent.click(screen.getByRole('button', { name }))
    expect(useApp.getState().settingsAsked?.section).toBe(place)
  }
})

test('the sheet presses the chat’s own Teams and folder buttons where they are', async () => {
  open()
  const teams = vi.fn()
  const folder = vi.fn()
  const buttons = (
    <>
      <button type="button" id="chat-teams-button" onClick={teams}>
        Teams
      </button>
      <button type="button" id="folder-button" onClick={folder}>
        Folder
      </button>
    </>
  )
  // (They are there before the sheet opens.)
  const { rerender } = render(buttons)
  rerender(
    <>
      {buttons}
      <ChatSheet />
    </>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Change teams…' }))
  expect(teams).toHaveBeenCalledTimes(1)
  await userEvent.click(screen.getByRole('button', { name: 'Change folders…' }))
  expect(folder).toHaveBeenCalledTimes(1)
})

test('a plain chat keeps what runs without asking in it, and is told the same line: everything else is in Settings', async () => {
  open({ project_id: null, teams_mode: 'none', teams: [], also_in: [] })
  render(<ChatSheet />)
  expect(screen.getByText('No folder')).toBeInTheDocument()
  expect(screen.queryByText(/KOLONİ’s defaults/)).toBeNull()
  // (no level of its own any more: no "Under the message box" said again, nothing taken from a project)
  expect(screen.queryByText('Under the message box')).toBeNull()
  expect(screen.queryByRole('region')).toBeNull()
  // (its own list, as More had it: no project to keep them in)
  expect(screen.queryByRole('button', { name: /run without asking →/ })).toBeNull()
  expect(screen.getByText('Runs without asking').nextSibling).toContainElement(
    screen.getByRole('button', { name: '1 rule' }),
  )
  // (where a panel's button is not there, its place is said)
  expect(screen.getByText('Set with the folder button.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Settings' }))
  expect(useApp.getState().settingsAsked?.section).toBe('agents')
})

test('a page scripts choice the server refuses is said under it', async () => {
  open()
  const setPageScripts = vi.fn().mockRejectedValue(new Error('the chat is gone'))
  useApp.setState({ setPageScripts })
  render(<ChatSheet />)
  await userEvent.selectOptions(screen.getByLabelText('Page scripts'), 'Always run in this chat')
  expect(await screen.findByRole('alert')).toHaveTextContent('the chat is gone')
})
