import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api, ApiError } from '../api/client'
import type { Project } from '../api/types'
import { useApp } from '../state/store'
import { ProjectPage } from './ProjectPage'

const project: Project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  measure_command: null,
  tests_found: {},
  test_commands: {},
  test_runs: [],
  memory_links: [],
  also_in: [],
  read_in: [],
  teams_mode: 'none',
  teams: [],
  pass_env: null,
  held_env: [],
  koloni: { rules_kept: false, rules: null, broken: [] },
}
const base = { project, onClose: () => {} }

/** The server, by what is asked: no map, no rules, no other project's instructions. */
function server(over: (path: string) => unknown = () => undefined) {
  return vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
    const said = over(path)
    if (said !== undefined) return said as never
    if (path.endsWith('/sites') || path.endsWith('/allowed')) return [] as never
    if (path.endsWith('/map')) throw new ApiError(404, 'no map')
    return { paths: [], more: 0, partial: false } as never
  })
}
beforeEach(() => void server())
afterEach(() => vi.restoreAllMocks())

test('the page is the project’s: its name and folder, what its .koloni/ keeps, its groups in one column with one Save, and Delete project below it', async () => {
  const onClose = vi.fn()
  render(<ProjectPage {...base} onClose={onClose} onSave={vi.fn()} />)
  const page = screen.getByRole('dialog', { name: 'Project · demo' })
  expect(page).toHaveTextContent('C:/demo')
  expect(page).toHaveTextContent('No setting of this project is kept in this folder.')
  expect(
    within(screen.getByRole('form', { name: 'Project page' }))
      .getAllByRole('heading', { level: 3 })
      .map(one => one.textContent),
  ).toEqual(['Commands', 'Tests and git', 'New chats here start with', 'Memory', 'Runs without asking'])
  // (The rules' own headings come under Runs without asking, not under Memory.)
  await userEvent.click(screen.getByRole('button', { name: 'Show the rules' }))
  const outline = within(screen.getByRole('form', { name: 'Project page' }))
    .getAllByRole('heading')
    .map(one => `${one.tagName} ${one.textContent}`)
  expect(
    outline.slice(outline.indexOf('H3 Runs without asking') + 1, outline.indexOf('H3 Runs without asking') + 3),
  ).toEqual(['H4 Sites agents open', 'H4 Commands and requests, by chat'])
  await userEvent.click(screen.getByRole('button', { name: 'Hide the rules' }))
  expect(screen.getByLabelText('Measure command')).toBeInTheDocument()
  expect(screen.getByLabelText('New chats’ teams')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Show the rules' })).toBeInTheDocument()
  // Nothing changed: no Save.
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  // Delete project is below the form, not in it: Enter in its name is not the page's Save.
  const remove = screen.getByRole('region', { name: 'Delete project' })
  expect(screen.getByRole('form', { name: 'Project page' })).not.toContainElement(remove)
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  expect(onClose).toHaveBeenCalled()
})

test('one Save sends what changed in every group of the page, where commands run whole with it', async () => {
  useApp.setState({ projects: [project, { ...project, id: 'q', name: 'Other one', root_path: 'C:/other' }] })
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectPage {...base} onSave={onSave} />)
  await userEvent.type(screen.getByLabelText('Secret variables commands may see'), 'NPM_TOKEN')
  await userEvent.type(screen.getByLabelText('Measure command'), 'python measure.py')
  await userEvent.selectOptions(screen.getByLabelText('New chats’ teams'), 'Orchestrator decides')
  await userEvent.click(screen.getByLabelText('Also look in the memory of Other one'))
  // (the page's status line: the project map's own is above it)
  expect(screen.getAllByRole('status').at(-1)).toHaveTextContent(
    '4 changes not saved: Secret variables commands may see, Measure command, New chats’ teams, Also look in the memory of',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledExactlyOnceWith({
    pass_env: 'NPM_TOKEN',
    measure_command: 'python measure.py',
    teams_mode: 'lead',
    teams: [],
    memory_links: ['q'],
  })
  useApp.setState({ projects: [] })
})

test('Commands says they run on this machine and names the shell; without PowerShell 7, or with only the Store’s, what 5.1 costs and how to get 7', () => {
  const store =
    "PowerShell 7 from the Store cannot be used (its commands' child processes escape KOLONİ's kill): install it with winget install --id Microsoft.PowerShell -e --source winget; until then commands run in Windows PowerShell 5.1 (Set-Content writes a UTF-8 BOM)"
  const said: [string | null, string | null, string][] = [
    ['PowerShell 7', null, 'KOLONİ does not isolate them. Commands run in PowerShell 7.'],
    [
      'Windows PowerShell',
      null,
      'PowerShell 7 not found: commands run in Windows PowerShell 5.1, where Set-Content writes a UTF-8 BOM — install PowerShell 7 to avoid it.',
    ],
    ['Windows PowerShell', store, `KOLONİ does not isolate them. ${store}.`],
    [null, null, 'KOLONİ does not isolate them.'],
  ]
  for (const [shell, shellNote, line] of said) {
    const view = render(<ProjectPage {...base} shell={shell} shellNote={shellNote} onSave={vi.fn()} />)
    const note = screen.getByText(/^Commands run on this machine, as you/)
    expect(note).toHaveTextContent(line)
    if (!shell) expect(note).not.toHaveTextContent('Commands run in')
    if (shellNote) expect(note).not.toHaveTextContent('PowerShell 7 not found')
    view.unmount()
  }
})

test('a secret variable is passed by name, and the held-back names are listed; none held back, none listed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(
    <ProjectPage {...base} project={{ ...project, held_env: ['GITHUB_TOKEN', 'OPENAI_API_KEY'] }} onSave={onSave} />,
  )
  const passed = screen.getByLabelText('Secret variables commands may see')
  expect(passed).toHaveValue('')
  expect(passed).toHaveAccessibleDescription(/Any other variable named like a secret is held back from commands\./)
  expect(passed).toHaveAccessibleDescription(/Held back from commands: GITHUB_TOKEN, OPENAI_API_KEY/)
  // (Hide secret files from commands is in Settings › When you’re asked since 0.1.11.)
  expect(screen.queryByLabelText(/^Hide secret files from commands/)).toBeNull()
  await userEvent.type(passed, ' OPENAI_API_KEY ')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ pass_env: 'OPENAI_API_KEY' })
  unmount()
  render(<ProjectPage {...base} onSave={vi.fn()} />)
  expect(screen.queryByText(/Held back from commands/)).not.toBeInTheDocument()
})

test('a server older than the page, without the secret fields, does not break it; unchanged, they are not sent', async () => {
  // (K-ayar-cokme: the page crashed on held_env before KOLONİ was restarted)
  const { pass_env: _p, held_env: _e, ...older } = project
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectPage {...base} project={older as Project} onSave={onSave} />)
  expect(screen.queryByText(/Held back from commands/)).not.toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Measure command'), 'python measure.py')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ measure_command: 'python measure.py' })
})

test('a refused save shows the reason and keeps the page open', async () => {
  const onSave = vi.fn().mockRejectedValue({ detail: 'the folder could not be written' })
  render(<ProjectPage {...base} onSave={onSave} />)
  await userEvent.type(screen.getByLabelText('Measure command'), 'python measure.py')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // (the project map's own alert, none read here, is above it)
  expect(await screen.findByText('the folder could not be written')).toHaveAttribute('role', 'alert')
  expect(screen.getByRole('form', { name: 'Project page' })).toBeInTheDocument()
})

test('the measure command is set beside the test command, saying its last line is the score; sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectPage {...base} onSave={onSave} />)
  const measure = screen.getByLabelText('Measure command')
  expect(measure).toHaveAccessibleDescription(
    /^The last line of its output is a number from 0 to 100: the score .* measured in its working copy\. Empty: nothing is measured\./,
  )
  await userEvent.type(measure, ' python measure.py ')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ measure_command: 'python measure.py' })
  unmount()
  onSave.mockClear()
  render(<ProjectPage {...base} project={{ ...project, measure_command: 'python measure.py' }} onSave={onSave} />)
  expect(screen.getByLabelText('Measure command')).toHaveValue('python measure.py')
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.clear(screen.getByLabelText('Measure command'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ measure_command: '' })
})

test('a test command the Orchestrator named is listed, its word that there are none too, with Forget it; with none, nothing of it is shown', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const named = {
    ...project,
    tests_found: {
      '.': { command: '', from: 'orchestrator', at: '2026-11-29T10:00:00' },
      web: { command: 'npm test', from: 'orchestrator', at: '2026-11-29T10:01:00' },
      // (one KOLONİ kept itself before 0.1.11 - its origin kept by the migration)
      api: { command: 'mvn test', from: 'guess', at: '2026-11-20T10:00:00' },
      // (slice 3b: one you turned down on its card - not run; Forget it forgets it too)
      lib: { command: 'make test', from: 'orchestrator', at: '2026-11-30T10:00:00', refused: true },
    },
  }
  const { unmount } = render(<ProjectPage {...base} project={named} onSave={onSave} />)
  const shown = screen.getByTestId('tests-found')
  expect(screen.getByText('Named by the Orchestrator')).toBeInTheDocument()
  expect(shown).toHaveTextContent('No tests in ./ - the Orchestrator says so, 2026-11-29.')
  expect(shown).toHaveTextContent('npm test in web/ - named by the Orchestrator, 2026-11-29.')
  expect(shown).toHaveTextContent('mvn test in api/ - kept by KOLONİ before 0.1.11, 2026-11-20.')
  expect(shown).toHaveTextContent(
    'make test in lib/ - named by the Orchestrator, turned down by you (Not this), 2026-11-30.',
  )
  expect(shown).toHaveTextContent('one you turned down is forgotten too')
  expect(shown).toHaveTextContent('Yours wins: set a part’s test command on the project map - the whole project’s too.')
  await userEvent.click(screen.getByRole('checkbox', { name: /^Forget it/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ forget_tests_found: true })
  unmount()
  render(<ProjectPage {...base} onSave={vi.fn()} />)
  expect(screen.queryByTestId('tests-found')).toBeNull()
})

test('the teams and other folders a new chat starts with: shown, changed and sent as a chat’s “Use for new chats” sends them', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectPage {...base} project={{ ...project, also_in: ['D:/lib'], read_in: ['D:/notes'] }} onSave={onSave} />)
  expect(screen.getByLabelText('New chats’ teams')).toHaveValue('none')
  expect(
    within(screen.getByRole('list', { name: 'New chats’ other folders' }))
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['D:/lib read and write', 'D:/notes read only'])
  await userEvent.selectOptions(screen.getByLabelText('New chats’ teams'), 'Orchestrator decides')
  await userEvent.click(screen.getByRole('button', { name: 'Remove D:/notes from new chats' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ teams_mode: 'lead', teams: [], also_in: ['D:/lib'], read_in: [] })
})

test('the other projects of this KOLONİ are offered to look in, read only; the whole list is sent only when changed', async () => {
  useApp.setState({
    projects: [
      project,
      { ...project, id: 'q', name: 'Other one', root_path: 'C:/other' },
      { ...project, id: 'z', name: 'Third', root_path: 'C:/third' },
    ],
  })
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectPage {...base} onSave={onSave} />)
  expect(screen.getByText(/^An agent’s recall also finds their notes, facts and earlier messages/)).toHaveTextContent(
    'nothing is written there',
  )
  // not itself
  expect(screen.queryByLabelText('Also look in the memory of demo')).toBeNull()
  await userEvent.click(screen.getByLabelText('Also look in the memory of Other one'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ memory_links: ['q'] })
  unmount()
  render(<ProjectPage {...base} project={{ ...project, memory_links: ['q'] }} onSave={onSave} />)
  expect(screen.getByLabelText('Also look in the memory of Other one')).toBeChecked()
  await userEvent.click(screen.getByLabelText('Also look in the memory of Other one'))
  await userEvent.click(screen.getByLabelText('Also look in the memory of Third'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ memory_links: ['z'] })
  useApp.setState({ projects: [] })
})

test('a place asked for: the rules shown, or its group brought into sight - each time it is asked', async () => {
  const into = vi.fn()
  Element.prototype.scrollIntoView = into
  try {
    const { rerender } = render(<ProjectPage {...base} asked={{ place: 'rules', n: 1 }} onSave={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Hide the rules' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('region', { name: 'Sites agents open' })).toBeInTheDocument()
    expect(into.mock.contexts.at(-1)).toHaveProperty('id', 'project-rules')
    rerender(<ProjectPage {...base} asked={{ place: 'memory-links', n: 2 }} onSave={vi.fn()} />)
    expect(into.mock.contexts.at(-1)).toHaveTextContent('Memory')
    rerender(<ProjectPage {...base} asked={{ place: 'new-chats', n: 3 }} onSave={vi.fn()} />)
    expect(into.mock.contexts.at(-1)).toHaveTextContent('New chats here start with')
  } finally {
    // (jsdom has none: taken off again, whatever happened - the files of a worker share their modules)
    Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
  }
})

// --- What the folder says (slice 86c, K-yabanci-talimat): at the top of the page -------------------------------------

test('a file of .koloni/ that is not read is said, and the folder’s rules are shown, read only', () => {
  const broken =
    '.koloni/rules.md is not read - it is larger than 1 KiB: the rules saved in KOLONİ are used, and a save here does not change the file'
  render(
    <ProjectPage
      {...base}
      project={{ ...project, koloni: { ...project.koloni, rules_kept: true, rules: 'Use tabs.', broken: [broken] } }}
      onSave={vi.fn()}
    />,
  )
  expect(screen.getByText(broken)).toBeInTheDocument()
  const rules = screen.getByRole('region', { name: 'This folder’s rules' })
  expect(rules).toHaveTextContent('Use tabs.')
  expect(rules).toHaveTextContent(
    /From \.koloni\/rules\.md, kept in git: every agent working here is given them\. You change them on the Memory page\./,
  )
  expect(within(rules).queryByRole('textbox')).toBeNull()
})

test('another project’s agent instructions below this folder are said, with how many more (K-yabanci-talimat)', async () => {
  const found = { paths: ['vendor/lib/CLAUDE.md', 'sub/.claude/'], more: 3, partial: false }
  const get = server(path => (path.endsWith('/others-instructions') ? found : undefined))
  const { unmount } = render(<ProjectPage {...base} onSave={vi.fn()} />)
  expect(await screen.findByText(/^Another project’s agent instructions/)).toHaveTextContent(
    /^Another project’s agent instructions are in this folder: vendor\/lib\/CLAUDE\.md, sub\/\.claude\/ \+3 more \(CLI agents load them by themselves\)$/,
  )
  expect(get).toHaveBeenCalledWith('/projects/p/others-instructions')
  unmount()
  // A walk cut short says so; none found says nothing.
  server(path => (path.endsWith('/others-instructions') ? { ...found, more: 0, partial: true } : undefined))
  const again = render(<ProjectPage {...base} onSave={vi.fn()} />)
  expect(await screen.findByText(/^Another project’s/)).toHaveTextContent(
    /sub\/\.claude\/ \(CLI agents load them by themselves\)\. Not every folder was looked in$/,
  )
  again.unmount()
  server(path => (path.endsWith('/others-instructions') ? { paths: [], more: 0, partial: true } : undefined))
  render(<ProjectPage {...base} onSave={vi.fn()} />)
  await act(async () => {}) // (the answer is in)
  expect(screen.queryByText(/^Another project’s/)).toBeNull()
})

// --- What saves itself on the page, and what its one Save sends (from settingsCells.test.tsx, 0.1.10) ----------------

test('Enter in the rules that run without asking - a box of theirs too - never saves the page', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectPage {...base} onSave={onSave} />)
  await userEvent.type(screen.getByLabelText('Measure command'), 'm')
  const rules = screen.getByRole('button', { name: 'Show the rules' })
  // (it controls the rules only once they are there)
  expect(rules).not.toHaveAttribute('aria-controls')
  await userEvent.click(rules)
  expect(rules).toHaveAttribute('aria-controls', 'rules-without-asking')
  const ask = await screen.findByRole('checkbox', { name: 'Ask first for the new site' })
  ask.focus()
  await userEvent.keyboard('{Enter}')
  expect(onSave).not.toHaveBeenCalled()
})

test('the rules are counted on their row without opening them', async () => {
  const rule = { id: 'r1', conversation_id: 'c1', prefix: 'npm test', danger: '', created_at: 't' }
  server(path =>
    path.endsWith('/allowed')
      ? [{ conversation_id: 'c1', title: 'Fix', commands: [rule], web: [] }]
      : path.endsWith('/sites')
        ? [{ id: 's' }]
        : undefined,
  )
  render(<ProjectPage {...base} onSave={vi.fn()} />)
  expect(await screen.findByText(/^2 rules: The project’s sites/)).toBeInTheDocument()
})

test('Forget it is sent while there is something to forget: saved, the bar goes', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const found = { '.': { command: 'pytest', from: 'orchestrator', at: '2026-11-20' } }
  const { rerender } = render(<ProjectPage {...base} project={{ ...project, tests_found: found }} onSave={onSave} />)
  await userEvent.click(screen.getByRole('checkbox', { name: /^Forget it/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ forget_tests_found: true })
  rerender(<ProjectPage {...base} project={{ ...project, tests_found: {} }} onSave={onSave} />)
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
})

test('a chat’s “Keep for this project” while the page is open: what was not changed here follows it, and the one Save does not send the old lists back; what was changed here stays, marked', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const shown = () =>
    within(screen.getByRole('list', { name: 'New chats’ other folders' }))
      .queryAllByRole('listitem')
      .map(li => li.textContent)
  const lib = { ...project, also_in: ['D:/lib'] }
  const { rerender, unmount } = render(<ProjectPage {...base} project={lib} onSave={onSave} />)
  // Kept for the project from the folder button (and its teams from a chat): the store's project now has them.
  const kept = { ...lib, read_in: ['D:/notes'], teams_mode: 'lead' as const }
  rerender(<ProjectPage {...base} project={kept} onSave={onSave} />)
  expect(shown()).toEqual(['D:/lib read and write', 'D:/notes read only'])
  expect(screen.getByLabelText('New chats’ teams')).toHaveValue('lead')
  await userEvent.type(screen.getByLabelText('Measure command'), 'python measure.py')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ measure_command: 'python measure.py' })
  unmount()
  // Changed here first (a folder taken off): kept as it is, and said as not saved.
  const again = render(<ProjectPage {...base} project={lib} onSave={onSave} />)
  await userEvent.click(screen.getByRole('button', { name: 'Remove D:/lib from new chats' }))
  again.rerender(<ProjectPage {...base} project={kept} onSave={onSave} />)
  expect(shown()).toEqual([])
  expect(screen.getAllByRole('status').at(-1)).toHaveTextContent(/not saved: .*Other folders/)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ also_in: [], read_in: [] })
})

test('a folder that is no git repository yet (added before 0.2.0) is offered “Make this a git repository”: what KOLONİ did is said, and the button goes', async () => {
  let offered = true
  server(path => (path.endsWith('/git-start') ? { offered, why_not: null } : undefined))
  const said = 'KOLONİ made this folder a git repository and committed 2 files as its first commit (abc1234).'
  const post = vi.spyOn(api, 'post').mockImplementation(async () => {
    offered = false
    return { ...project, git_start: said } as never
  })
  render(<ProjectPage {...base} onSave={vi.fn()} />)
  const group = await screen.findByRole('region', { name: 'Git repository' })
  await userEvent.click(within(group).getByRole('button', { name: 'Make this a git repository' }))
  expect(post).toHaveBeenCalledWith('/projects/p/git-start')
  expect(await within(group).findByText(said)).toBeInTheDocument()
  await vi.waitFor(() => expect(within(group).queryByRole('button')).toBeNull())
})

test('what KOLONİ said when the project was added stays on the page; a repository with a commit is offered nothing', async () => {
  const said = 'KOLONİ did not make this folder a git repository: git was not found on this machine.'
  server(path => (path.endsWith('/git-start') ? { offered: false, why_not: null } : undefined))
  render(<ProjectPage {...base} project={{ ...project, git_start: said }} onSave={vi.fn()} />)
  const group = screen.getByRole('region', { name: 'Git repository' })
  expect(group).toHaveTextContent(said)
  expect(within(group).queryByRole('button')).toBeNull()
})

test('where no first commit is made, the page says why and offers no button', async () => {
  const why = 'this repository has changes staged and no commit yet: make its first commit yourself'
  server(path => (path.endsWith('/git-start') ? { offered: false, why_not: why } : undefined))
  render(<ProjectPage {...base} onSave={vi.fn()} />)
  const group = await screen.findByRole('region', { name: 'Git repository' })
  expect(group).toHaveTextContent(`No first commit is made here: ${why}.`)
  expect(within(group).queryByRole('button')).toBeNull()
})
