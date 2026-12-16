import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Project, ProjectMap as MapOf } from '../api/types'
import { useApp } from '../state/store'
import { ProjectMap } from './ProjectMap'

const project = { id: 'p', name: 'Skyulf' } as Project
// (slice 3a: the command the Orchestrator named for frontend/, kept under the folder's key)
const named = { ...project, tests_found: { frontend: { command: 'npx vitest run', from: 'orchestrator', at: 't' } } }
const part = (path: string, more: Partial<MapOf['parts'][number]> = {}): MapOf['parts'][number] => ({
  path,
  language: 'Python',
  files: 412,
  more: false,
  agents_md: false,
  test: null,
  edited: false,
  ...more,
})
const map: MapOf = {
  git: true,
  big: true,
  partial: false,
  not_copied: ['data/', 'mlruns/'],
  parts: [
    part('skyulf-core/', {
      agents_md: true,
      test: '..\\.venv\\Scripts\\python.exe -m pytest',
      edited: true,
    }),
    part('frontend/', { language: 'TypeScript', files: 1000, more: true }),
  ],
}

afterEach(() => vi.restoreAllMocks())

test('the map lists each part with its language, files, AGENTS.md and test, and what is not copied', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(map as never)
  render(<ProjectMap project={named} />)
  const table = await screen.findByRole('table', { name: 'Parts of this folder' })
  expect(screen.getByText('Skyulf (git, 2 parts)')).toBeInTheDocument()
  // (0.1.7: the whole project's row first, where no part is at its root - its test command may be set)
  const [whole, core, front] = within(table).getAllByRole('row').slice(1)
  expect(whole).toHaveTextContent(/^\.\/the whole project0✗/)
  expect(within(whole).getByLabelText('Test command for ./')).toHaveValue('')
  expect(within(core).getByRole('rowheader')).toHaveTextContent('skyulf-core/')
  expect(core).toHaveTextContent(/^skyulf-core\/Python412✓Remove$/)
  expect(within(core).getByLabelText('Test command for skyulf-core/')).toHaveValue(
    '..\\.venv\\Scripts\\python.exe -m pytest',
  )
  // (none of yours: the one the Orchestrator named, where there is one)
  expect(front).toHaveTextContent(/TypeScript1000\+✗named$/)
  expect(within(front).getByLabelText('Test command for frontend/')).toHaveAttribute('placeholder', 'npx vitest run')
  expect(within(whole).getByLabelText('Test command for ./')).toHaveAttribute(
    'placeholder',
    'the Orchestrator names one when it checks',
  )
  expect(screen.getByText('Not copied (git ignores, the project is big): data/, mlruns/')).toBeInTheDocument()
  // (what a command written here means: it runs without a card, a named one does not)
  expect(screen.getByText(/A command you write here runs in its part without a card/)).toBeInTheDocument()
  expect(api.get).toHaveBeenCalledWith('/projects/p/map')
})

test('a command KOLONİ kept itself before 0.1.11 is marked kept, not named', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(map as never)
  const old = { ...project, tests_found: { frontend: { command: 'npm test', from: 'guess', at: 't' } } }
  render(<ProjectMap project={old} />)
  const box = await screen.findByLabelText('Test command for frontend/')
  expect(box).toHaveAttribute('placeholder', 'npm test')
  expect(box.closest('tr')).toHaveTextContent(/TypeScript1000\+✗kept$/)
})

test('a named command you turned down on its card (Not this) is marked so, not named', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(map as never)
  const turned = {
    ...project,
    tests_found: { frontend: { command: 'npm test', from: 'orchestrator', at: 't', refused: true } },
  }
  render(<ProjectMap project={turned} />)
  const box = await screen.findByLabelText('Test command for frontend/')
  expect(box).toHaveAttribute('placeholder', 'npm test')
  expect(box.closest('tr')).toHaveTextContent(/TypeScript1000\+✗turned down$/)
})

test('a test command is saved with Enter, taken back with Escape, and Refresh scans again', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(map as never)
  const edited = { ...map, parts: [map.parts[0], { ...map.parts[1], test: 'npm test', edited: true }] }
  const put = vi.spyOn(api, 'put').mockResolvedValue(edited as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue(edited as never)
  render(<ProjectMap project={project} />)
  const box = await screen.findByLabelText('Test command for frontend/')
  await userEvent.type(box, 'npm run x')
  expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(box).toHaveValue('')
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.type(box, 'npm test{Enter}')
  expect(put).toHaveBeenCalledWith('/projects/p/map/test', { path: 'frontend/', command: 'npm test' })
  expect(await screen.findByRole('status')).toHaveTextContent('Saved')
  expect(box).toHaveValue('npm test')
  // (the user's own now: a way back to the Orchestrator's instead)
  expect(screen.getByRole('button', { name: 'Remove your command for frontend/' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Refresh' }))
  expect(post).toHaveBeenCalledWith('/projects/p/map/refresh')
  expect(await screen.findByRole('status')).toHaveTextContent('Refreshed')
})

test('a part saved empty is no test; Remove gives it back to the Orchestrator', async () => {
  const noTest = { ...map, parts: [{ ...map.parts[0], test: null, edited: true }, map.parts[1]] }
  const back = { ...map, parts: [{ ...map.parts[0], test: null, edited: false }, map.parts[1]] }
  let maps = 0
  // (and the project, read again after each: `reread`)
  const get = vi
    .spyOn(api, 'get')
    .mockImplementation(async path => (path === '/projects/p' ? project : maps++ ? back : map) as never)
  const put = vi.spyOn(api, 'put').mockResolvedValue(noTest as never)
  const del = vi.spyOn(api, 'delete').mockResolvedValue(undefined)
  render(<ProjectMap project={project} />)
  const box = await screen.findByLabelText('Test command for skyulf-core/')
  await userEvent.clear(box)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(put).toHaveBeenCalledWith('/projects/p/map/test', { path: 'skyulf-core/', command: '' })
  expect(box).toHaveValue('')
  expect(box).toHaveAttribute('placeholder', 'no test')
  await userEvent.click(await screen.findByRole('button', { name: 'Remove your command for skyulf-core/' }))
  expect(del).toHaveBeenCalledWith('/projects/p/map/test?path=skyulf-core%2F')
  expect(get.mock.calls.filter(([path]) => path === '/projects/p/map')).toHaveLength(2)
  await vi.waitFor(() =>
    expect(screen.getByLabelText('Test command for skyulf-core/')).toHaveAttribute(
      'placeholder',
      'the Orchestrator names one when it checks',
    ),
  )
})

test('a saved test command reads the project again: the page holds the commands the server now runs', async () => {
  const read = { ...project, test_commands: { 'frontend/': 'npm test' } }
  useApp.setState({ projects: [project] })
  const get = vi.spyOn(api, 'get').mockImplementation(async path => (path === '/projects/p' ? read : map) as never)
  vi.spyOn(api, 'put').mockResolvedValue(map as never)
  render(<ProjectMap project={project} />)
  await userEvent.type(await screen.findByLabelText('Test command for frontend/'), 'npm test{Enter}')
  await vi.waitFor(() => expect(useApp.getState().projects).toEqual([read]))
  expect(get).toHaveBeenCalledWith('/projects/p')
})

test('a refused save is said and the typed command stays', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(map as never)
  vi.spyOn(api, 'put').mockRejectedValue(new Error('origin not allowed'))
  render(<ProjectMap project={project} />)
  const box = await screen.findByLabelText('Test command for frontend/')
  await userEvent.type(box, 'npm test')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('origin not allowed')
  expect(box).toHaveValue('npm test')
})

test('the map’s line: one part, no git, and that not every folder was looked in; while it is read, Looking…; none found says so', async () => {
  let told: (read: MapOf) => void = () => {}
  vi.spyOn(api, 'get').mockImplementation(() => new Promise(resolve => (told = resolve as typeof told)))
  const { rerender } = render(<ProjectMap project={project} />)
  expect(screen.getByRole('status')).toHaveTextContent(/^Looking…$/)
  expect(screen.queryByText(/^Skyulf \(/)).toBeNull()
  told({ ...map, git: false, big: false, partial: true, not_copied: [], parts: [part('app/')] })
  expect(await screen.findByText(/^Skyulf \(1 part\)/)).toHaveTextContent(
    /^Skyulf \(1 part\) · not every folder was looked in$/,
  )
  expect(screen.getByText('· not every folder was looked in')).toHaveClass('muted')
  expect(screen.getByRole('status')).toHaveTextContent(/^$/)
  expect(screen.queryByText(/Not copied|Too big to copy|No part found/)).toBeNull()
  rerender(<ProjectMap project={{ ...project, id: 'q' }} />)
  told({ ...map, git: false, parts: [] })
  expect(await screen.findByText('Skyulf (0 parts)')).toBeInTheDocument()
  expect(
    screen.getByText(
      'No part found: no folder has a project file. A test command for the whole project still runs from its root.',
    ),
  ).toHaveClass('muted')
  expect(screen.getByText('Too big to copy: agents work in the folder itself.')).toHaveClass('choice-note')
  expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(2) // (the whole project's row alone)
})

test('a map that cannot be read says why, and no longer says it is looking', async () => {
  vi.spyOn(api, 'get').mockRejectedValue(new Error('down'))
  render(<ProjectMap project={project} />)
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent(/^$/)
})
