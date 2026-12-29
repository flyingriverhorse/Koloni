import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { expect, test, vi } from 'vitest'
import type { Skill, SkillFound, SkillPreview, SkillRecordRow } from '../api/types'
import { agent } from '../test-fixtures'
import { SkillsSection } from '../tools/Skills'
import { addressOf, READY_SKILLS } from '../tools/skillList'
import { ScriptsLeave, SkillShown } from './SkillApproval'
import { SkillBars } from './SkillWindow'
import { LeftOut } from './AgentDetails'

const found: SkillFound = {
  name: 'tidy',
  description: 'Keep changes small and plain.',
  license: 'MIT License',
  text: '---\nname: tidy\n---\nWrite the least code that works.',
  files: ['SKILL.md', 'LICENSE', 'scripts/check.py'],
  size: 2048,
  scripts: ['scripts/check.py'],
  source: 'C:\\skills\\tidy',
}
const shown = (over: Partial<SkillPreview> = {}): SkillPreview => ({
  ...found,
  script_texts: { 'scripts/check.py': "print('checked')" },
  skipped: ['.env'],
  sha256: 'sum',
  seen: { read: 1, reaches: {}, programs: [], addresses: [], env: [], whole_env: false, hidden: [], unread: [] },
  injection_rules: [],
  allowed_tools: [],
  programs: [],
  read_whole: true,
  runs_as_it_loads: [],
  shell_blocks: 0,
  ...over,
})
const skill = (over: Partial<Skill> = {}): Skill => ({
  ...found,
  id: 's1',
  folder: 'C:\\koloni\\runtime\\skills\\s1',
  scripts_run_unasked: true,
  enabled: true,
  needs: { groups: [], mcp: [], unknown: [], tools: {} },
  version: null,
  ...over,
})
const NEEDS_SHELL = { groups: ['shell'], mcp: [], unknown: ['Task'], tools: { shell: ['run_command'] } }
const row = (over: Partial<SkillRecordRow> = {}): SkillRecordRow => ({
  skill: 'tidy',
  role_name: 'Coder',
  provider_name: 'Local',
  model_id: 'big-model',
  agents: 6,
  ended: { done: 5, failed: 1, stopped_by_koloni: 0, stopped_by_user: 0, interrupted: 0 },
  steps: 12,
  seconds: null,
  input_tokens: null,
  output_tokens: null,
  changes: { taken: 0, rejected: 0 },
  compared: { chosen: 0, not_chosen: 0 },
  rediscovery: null,
  taken_in: 5,
  turned_down: 0,
  cost: null,
  ...over,
})

const actions = () => ({
  onPreviewSkill: vi.fn().mockResolvedValue(
    shown({
      name: 'plain',
      license: null,
      scripts: ['go.sh'],
      script_texts: { 'go.sh': 'echo go' },
      source: 'https://github.com/a/b@abc',
    }),
  ),
  onAddSkill: vi.fn().mockResolvedValue(skill({ id: 's2', name: 'plain' })),
  onSkillLeave: vi.fn().mockResolvedValue(undefined),
  onSkillOn: vi.fn().mockResolvedValue(undefined),
  onDeleteSkill: vi.fn().mockResolvedValue(undefined),
  onSkillRecord: vi.fn().mockResolvedValue([]),
})
/** The Skills tab of the Tools page. */
function section(skills: Skill[], a = actions(), over: Partial<ComponentProps<typeof SkillsSection>> = {}) {
  render(<SkillsSection skills={skills} adding={false} onAdding={vi.fn()} {...a} {...over} />)
  return a
}
const jar = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name}( |$)`) })
const panel = () => document.querySelector<HTMLElement>('.open-panel')!

test('each jar says who read its skill lately: a bee and a name for each role, more than two and more than six in words; turned off, or not read lately', async () => {
  const names = ['Coder', 'Tester', 'Debugger', 'Writer', 'Lead', 'Reviewer', 'Researcher', 'Architect']
  const records = [
    ...names.map((role_name, at) => row({ skill: 'all', role_name, agents: 9 - at })),
    // one role on two models is one bee
    row({ skill: 'one', agents: 2 }),
    row({ skill: 'one', model_id: 'small', agents: 2 }),
    row({ skill: 'two', role_name: 'Writer', agents: 1 }),
    row({ skill: 'two', role_name: 'Lead', agents: 3 }),
    row({ skill: 'off' }),
  ]
  const named = (name: string, over: Partial<Skill> = {}) => skill({ id: name, name, ...over })
  const off = named('off', { enabled: false })
  section([named('one'), named('two'), named('all'), off, named('release-notes'), named('my-documentation')], {
    ...actions(),
    onSkillRecord: vi.fn().mockResolvedValue(records),
  })
  // (a long word on a label parts in its middle, where it must)
  expect(screen.getByText('My docume\u00ADntation')).toBeInTheDocument()
  // (nothing is said of who read it before the record is there)
  expect(jar('One')).toHaveAccessibleName('One')
  await waitFor(() => expect(jar('One')).toHaveAccessibleName('One Coder'))
  const bees = (name: string) => jar(name).querySelectorAll('.bee').length
  expect(bees('One')).toBe(1)
  expect(jar('Two')).toHaveAccessibleName('Two Orchestrator, Writer')
  expect(jar('All')).toHaveAccessibleName('All Coder and 7 more')
  expect(bees('All')).toBe(6)
  expect(jar('Release notes')).toHaveAccessibleName('Release notes Not read lately')
  expect(bees('Release notes')).toBe(0)
  // turned off it is empty: no honey, no bee
  expect(jar('Off')).toHaveAccessibleName('Off Turned off')
  expect(bees('Off')).toBe(0)
  expect(jar('Off').querySelector('.jar-shine')).toBeNull()
  expect(jar('One').querySelector('.jar-shine')).not.toBeNull()
  expect(jar('Release notes')).toHaveAttribute('aria-expanded', 'false')
})

test('a jar opens its panel: what it is for, where from, its text, its scripts’ leave and how it did', async () => {
  const records = [
    row(),
    row({ provider_name: 'agy', model_id: 'flash', role_name: 'Reviewer', agents: 3 }),
    row({ skill: 'notes' }),
  ]
  const a = { ...actions(), onSkillRecord: vi.fn().mockResolvedValue(records) }
  section([skill({ version: '1.2', needs: NEEDS_SHELL }), skill({ id: 's3', name: 'notes', scripts: [] })], a)
  expect(panel()).toBeNull()
  await userEvent.click(jar('Tidy'))
  expect(jar('Tidy')).toHaveAttribute('aria-expanded', 'true')
  const tidy = within(screen.getByRole('region', { name: 'Keep changes small and plain.' }))
  // its rows of the record only, in one line
  expect(panel()).toHaveTextContent(
    'tidy, from C:\\skills\\tidy. Read in 9 jobs in the last 30 days: Coder 6, Reviewer 3.',
  )
  expect(tidy.getByText('shell')).toBeInTheDocument()
  expect(tidy.getByText('Task (unknown)')).toBeInTheDocument()
  expect(tidy.getByText('An agent without them is not given it.')).toBeInTheDocument()
  // its text, whole, with its version, licence and files
  await userEvent.click(tidy.getByRole('button', { name: 'Read it' }))
  const text = within(tidy.getByRole('group', { name: 'What tidy says' }))
  expect(text.getByText(/v1\.2 · from C:\\skills\\tidy/)).toBeInTheDocument()
  expect(text.getByText('MIT License')).toBeInTheDocument()
  expect(text.getByText(/Write the least code that works\./)).toBeInTheDocument()
  expect(text.getByText('SKILL.md, LICENSE, scripts/check.py')).toBeInTheDocument()
  await userEvent.click(tidy.getByRole('button', { name: 'Close it' }))
  expect(tidy.queryByRole('group', { name: 'What tidy says' })).toBeNull()
  // how it did, by model and role, from five jobs
  await userEvent.click(tidy.getByRole('button', { name: 'How it did' }))
  expect(tidy.getByText('5/6')).toBeInTheDocument()
  expect(tidy.getAllByText('< 5 jobs')).toHaveLength(1)
  // its scripts: named, and what a yes to them is
  const free = tidy.getByRole('radio', { name: 'Run without asking' })
  expect(free).toBeChecked()
  expect(free).toHaveAccessibleDescription(
    /^Saying yes to this is agreeing that every agent with Run commands may run them\..* go to the judge too, told so\.$/,
  )
  expect(tidy.getByText('scripts/check.py')).toBeInTheDocument()
  await userEvent.click(tidy.getByRole('radio', { name: 'A second model looks at each run first' }))
  expect(a.onSkillLeave).toHaveBeenCalledWith('s1', false)
  await userEvent.click(tidy.getByRole('button', { name: 'Turn off' }))
  expect(a.onSkillOn).toHaveBeenCalledWith('s1', false)
  // one without scripts asks nothing of them; pressed again, its jar closes
  await userEvent.click(jar('Notes'))
  expect(screen.queryByRole('radio')).toBeNull()
  // nobody is asked who should have it: no agent to pick, nothing to teach
  expect(
    within(panel())
      .getAllByRole('button')
      .map(button => button.textContent),
  ).toEqual(['Read it', 'Turn off', 'Remove', 'How it did '])
  await userEvent.click(jar('Notes'))
  expect(panel()).toBeNull()
})

test('where the record cannot be read, the panel says so and names no number', async () => {
  section([skill()], { ...actions(), onSkillRecord: vi.fn().mockRejectedValue(new Error('down')) })
  await userEvent.click(jar('Tidy'))
  expect(jar('Tidy')).toHaveAccessibleName('Tidy')
  await userEvent.click(screen.getByRole('button', { name: 'How it did' }))
  expect(await screen.findByText('The record could not be read: down')).toBeInTheDocument()
  expect(panel()).not.toHaveTextContent('30 days')
})

test('a ready skill is read from GitHub and shown, then added', async () => {
  const a = actions()
  a.onPreviewSkill.mockResolvedValue(shown({ name: 'test-driven-development', source: 'https://github.com/o/s@abc' }))
  a.onAddSkill.mockResolvedValue(skill({ id: 's2', name: 'test-driven-development' }))
  section([], a)
  expect(screen.getByText('The shelf is empty')).toBeInTheDocument()
  expect(screen.getByText('Writes the test first, then the code')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add Test driven development' }))
  expect(a.onPreviewSkill).toHaveBeenCalledWith({
    github: 'https://github.com/obra/superpowers/tree/main/skills/test-driven-development',
  })
  // read, not added: its licence, files, scripts and what is not copied are there first
  const add = await screen.findByRole('button', { name: 'Add skill' })
  expect(a.onAddSkill).not.toHaveBeenCalled()
  expect(screen.getByText('MIT License')).toBeInTheDocument()
  expect(screen.getByText('.env')).toBeInTheDocument()
  expect(screen.getByText('Show SKILL.md')).toBeInTheDocument()
  expect(screen.getByText('Show scripts/check.py')).toBeInTheDocument()
  await userEvent.click(screen.getByLabelText('Run the scripts of test-driven-development without asking'))
  await userEvent.click(add)
  // from the commit it was read at, with the user's word on its scripts
  expect(a.onAddSkill).toHaveBeenCalledWith({ github: 'https://github.com/o/s@abc' }, false, 'sum', false)
})

test('each ready skill is read from where it is kept', () => {
  const at = Object.fromEntries(READY_SKILLS.map(ready => [ready.name, addressOf(ready)]))
  expect(at['frontend-design']).toBe(
    'https://github.com/anthropics/claude-plugins-official/tree/main/plugins/frontend-design/skills/frontend-design',
  )
  expect(at.ponytail).toBe('https://github.com/DietrichGebert/ponytail/tree/main/skills/ponytail')
})

test('a ready skill that cannot be read says why and adds nothing; Cancel puts it away', async () => {
  const a = actions()
  a.onPreviewSkill.mockRejectedValueOnce(new Error('GitHub could not be reached'))
  section([], a)
  const add = () => screen.getByRole('button', { name: 'Add Verification before completion' })
  await userEvent.click(add())
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Verification before completion was not added: GitHub could not be reached',
  )
  await userEvent.click(add())
  await userEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
  expect(a.onAddSkill).not.toHaveBeenCalled()
  expect(add()).toHaveFocus()
})

test('the search finds the ready skills and those on the shelf, and says when there is none', async () => {
  const kept = skill({ name: 'test-driven-development' })
  const props = { adding: false, onAdding: vi.fn(), ...actions() }
  const { rerender } = render(<SkillsSection skills={[kept]} {...props} wanted="review" />)
  const offers = () => screen.queryAllByRole('button', { name: /^Add / }).map(button => button.ariaLabel)
  expect(offers()).toEqual(['Add Ponytail review', 'Add Requesting code review', 'Add Receiving code review'])
  rerender(<SkillsSection skills={[kept]} {...props} wanted="the test first" />)
  expect(offers()).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: 'Show Test driven development' }))
  expect(jar('Test driven development')).toHaveAttribute('aria-expanded', 'true')
  rerender(<SkillsSection skills={[kept]} {...props} wanted="zebra" />)
  expect(screen.getByText('None of these does that')).toBeInTheDocument()
})

test('a skill is added from a folder after its scripts, licence and what is not copied are shown', async () => {
  const a = section([skill()], actions(), { adding: true })
  await userEvent.type(screen.getByLabelText('Skill folder'), 'C:\\skills\\plain{Enter}')
  expect(a.onPreviewSkill).toHaveBeenCalledWith({ folder: 'C:\\skills\\plain' })
  expect(await screen.findByText('go.sh')).toBeInTheDocument()
  expect(screen.getByText('.env')).toBeInTheDocument() // not copied, and said so
  await userEvent.click(screen.getByText('Show go.sh'))
  expect(screen.getByText('echo go')).toBeVisible()
  const leave = screen.getByLabelText('Run the scripts of plain without asking')
  expect(leave).toBeChecked()
  await userEvent.click(leave)
  await userEvent.click(screen.getByRole('button', { name: 'Add skill' }))
  expect(a.onAddSkill).toHaveBeenCalledWith({ folder: 'C:\\skills\\plain' }, false, 'sum', false)
})

test('one of a kept name is a Replace, said so', async () => {
  const a = { ...actions(), onAddSkill: vi.fn().mockResolvedValue(skill({ id: 's2', name: 'Tidy' })) }
  a.onPreviewSkill.mockResolvedValue(shown({ name: 'Tidy' }))
  section([skill()], a, { adding: true })
  await userEvent.type(screen.getByLabelText('Skill folder'), 'C:\\skills\\tidy{Enter}')
  const replace = await screen.findByRole('button', { name: 'Replace skill' })
  expect(replace).toHaveAccessibleDescription(/is kept already: this replaces it\./)
  await userEvent.click(replace)
  expect(a.onAddSkill).toHaveBeenCalledWith({ folder: 'C:\\skills\\tidy' }, true, 'sum', true)
})

test('a skill is removed only on a yes, and the focus goes to the jar beside it', async () => {
  const a = section([skill(), skill({ id: 's3', name: 'notes' })])
  await userEvent.click(jar('Tidy'))
  // B-337: KOLONİ's own question in the panel, never the browser's.
  const asked = () =>
    screen.getByRole('alertdialog', {
      name: 'Remove the skill tidy? No agent sees it any more, and KOLONİ’s copy of it is removed. It cannot be undone.',
    })
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Keep it' }))
  expect(a.onDeleteSkill).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Remove it' }))
  expect(a.onDeleteSkill).toHaveBeenCalledWith('s1')
  await waitFor(() => expect(jar('Notes')).toHaveFocus())
  expect(panel()).toBeNull()
})

test('from GitHub it is added from the commit it was read at', async () => {
  const a = section([], actions(), { adding: true })
  await userEvent.type(screen.getByLabelText('From GitHub'), 'https://github.com/a/b')
  await userEvent.click(screen.getByRole('button', { name: 'Read from GitHub' }))
  expect(a.onPreviewSkill).toHaveBeenCalledWith({ github: 'https://github.com/a/b' })
  await userEvent.click(await screen.findByRole('button', { name: 'Add skill' }))
  expect(a.onAddSkill).toHaveBeenCalledWith({ github: 'https://github.com/a/b@abc' }, true, 'sum', false)
})

/** A file of a chosen folder, with the path the browser gives it there. */
const picked = (path: string, text: string) => {
  const file = new File([text], path.split('/').pop() ?? path)
  Object.defineProperty(file, 'webkitRelativePath', { value: path })
  return file
}

test('a chosen folder is sent as base64, without its .git, and added as it was shown', async () => {
  const a = section([], actions(), { adding: true })
  expect(screen.getByRole('button', { name: 'Choose folder…' })).toBeInTheDocument()
  const input = screen.getByLabelText("A skill's folder to upload")
  expect(input).toHaveAttribute('webkitdirectory')
  await userEvent.upload(input, [picked('plain/SKILL.md', 'hi'), picked('plain/.git/HEAD', 'ref')])
  const upload = { files: [{ path: 'plain/SKILL.md', data: btoa('hi') }] }
  await waitFor(() => expect(a.onPreviewSkill).toHaveBeenCalledWith({ upload }))
  await userEvent.click(await screen.findByRole('button', { name: 'Add skill' }))
  expect(a.onAddSkill).toHaveBeenCalledWith({ upload }, true, 'sum', false)
})

test('a .zip is sent whole as base64, and one larger than a .zip may be is refused here', async () => {
  const a = section([], actions(), { adding: true })
  expect(screen.getByRole('button', { name: 'Upload .zip…' })).toBeInTheDocument()
  const input = screen.getByLabelText("A skill's .zip to upload")
  const big = new File(['x'], 'big.zip')
  Object.defineProperty(big, 'size', { value: 25 * 1024 * 1024 + 1 })
  await userEvent.upload(input, big)
  expect(await screen.findByRole('alert')).toHaveTextContent('A skill’s .zip is at most 25 MiB')
  expect(screen.getByRole('alert')).not.toHaveTextContent('folder')
  expect(a.onPreviewSkill).not.toHaveBeenCalled()
  // one over 5 MiB (its .git, say) is sent: what it keeps is held to 5 MiB by the app
  const withGit = new File(['PK'], 'with-git.zip')
  Object.defineProperty(withGit, 'size', { value: 5 * 1024 * 1024 + 1 })
  await userEvent.upload(input, withGit)
  await waitFor(() => expect(a.onPreviewSkill).toHaveBeenCalledWith({ upload: { zip: btoa('PK') } }))
})

const pending: SkillPreview = shown({ license: null })

// (0.2.1's k-ag-kartsiz: an agent's add_skill is Full auto's judge's - no card; a skill shown before you add it
// yourself, and its scripts' leave, are these parts)
test('a skill is shown with its text, files, size, licence and scripts, and its scripts’ leave', async () => {
  const onChange = vi.fn()
  render(
    <>
      <SkillShown skill={pending} />
      <ScriptsLeave id="k1" skill={pending} texts={pending.script_texts} checked onChange={onChange} />
    </>,
  )
  expect(screen.getByText('licence unknown')).toBeInTheDocument()
  expect(screen.getByText(/3 files, 2\.0 KiB\./)).toBeInTheDocument()
  expect(screen.getByText('scripts/check.py')).toBeInTheDocument()
  expect(screen.getByText('.env')).toBeInTheDocument()
  // (0.2.1: no command card - its scripts without that leave, or once changed, go to the judge)
  expect(screen.getByLabelText('Run the scripts of tidy without asking')).toHaveAccessibleDescription(
    'Saying yes to this is agreeing that every agent with Run commands may run them. Any other command goes to Full auto’s judge as before, and once a ' +
      'file of the skill has changed since it was added its scripts go to the judge too, told so.',
  )
  await userEvent.click(screen.getByText('Show scripts/check.py'))
  expect(screen.getByText("print('checked')")).toBeVisible()
  await userEvent.click(screen.getByLabelText('Run the scripts of tidy without asking'))
  expect(onChange).toHaveBeenCalledWith(false)
})

test('a skill shown says what its scripts name outright, and that one which hides it cannot be trusted', () => {
  const seen = {
    ...pending.seen,
    reaches: { programs: ['subprocess'] },
    programs: ['curl'],
    hidden: ['exec in scripts/check.py'],
  }
  render(<SkillShown skill={{ ...pending, seen }} />)
  expect(screen.getByRole('alert')).toHaveTextContent(
    'It hides what it does (exec in scripts/check.py): what is said below of it cannot be trusted.',
  )
  expect(screen.getByText('curl')).toBeInTheDocument()
  expect(screen.getByText('What its SKILL.md tells an agent to do: read it below.')).toBeInTheDocument()
})

test('slice 92: a skill shown lists its files, what runs as a program, its allowed-tools and the commands it would run', () => {
  const told = {
    ...pending,
    programs: ['bin/go', 'setup.bat'],
    allowed_tools: ['Read', 'Bash(git push:*)'],
    runs_as_it_loads: ['First !`git status` is read.'],
    shell_blocks: 2,
    read_whole: false,
  }
  const { rerender } = render(<SkillShown skill={told} />)
  expect(screen.getByText(/^Its files:/)).toHaveTextContent('Its files: SKILL.md, LICENSE, scripts/check.py')
  expect(screen.getByText('bin/go, setup.bat').parentElement).toHaveTextContent(
    'Files that run as programs: bin/go, setup.bat. KOLONİ does not run them',
  )
  expect(screen.getByText('Read, Bash(git push:*)').parentElement).toHaveTextContent(
    'It declares allowed-tools: Read, Bash(git push:*). KOLONİ gives a skill none of them',
  )
  expect(screen.getByText('First !`git status` is read.')).toBeInTheDocument()
  expect(screen.getByText(/Its SKILL\.md has 2 shell blocks/)).toBeInTheDocument()
  expect(screen.getByText(/a #! line in another file is not seen here/)).toBeInTheDocument()
  // none of them: it says it declares no tools, and nothing of the rest
  rerender(<SkillShown skill={pending} />)
  expect(screen.getByText('It declares no allowed-tools.')).toBeInTheDocument()
  expect(screen.queryByText(/Files that run as programs|shell block|Claude Code would run|#! line/)).toBeNull()
  // one block is said as one
  rerender(<SkillShown skill={{ ...pending, shell_blocks: 1 }} />)
  expect(screen.getByText(/Its SKILL\.md has a shell block: commands it/)).toHaveClass('cmd-approval-note')
})

test('an agent’s Details name the skills it is not given, by why; none left out, no line', () => {
  const coder = agent('r', 'running', {
    role_name: 'Researcher',
    skills: { given: [], left_out: { ship: 'no shell', tidy: 'not for this CLI', deploy: 'no shell' } },
  })
  const { rerender } = render(<LeftOut agent={coder} />)
  expect(screen.getByText(/^Skills/)).toHaveTextContent(
    'Skills not given: ship, deploy (no shell); tidy (not for this CLI)',
  )
  rerender(<LeftOut agent={agent('r', 'running', { role_name: 'Researcher' })} />)
  expect(screen.queryByText(/^Skills/)).toBeNull()
})

test('a skill’s bars: where each ran, and what it measures in words', async () => {
  const rows = [
    row({ agents: 6, taken_in: 5, steps: 12.4, cost: null }),
    row({
      role_name: 'Tester',
      provider_name: null,
      model_id: null,
      agents: 5,
      taken_in: 1,
      steps: null,
      cost: null,
    }),
    row({ role_name: 'Writer', agents: 1 }),
  ]
  const { container } = render(<SkillBars rows={rows} />)
  const bars = () =>
    Array.from(container.querySelectorAll('.skill-bar'), bar =>
      Array.from(bar.children, cell => `${cell.tagName}:${cell.textContent}`),
    )
  expect(bars()).toEqual([
    ['SPAN:Local · big-model · Coder', 'METER:', 'SPAN:5/6', 'SPAN:6 jobs'],
    ['SPAN:a provider not on record · a model not on record · Tester', 'METER:', 'SPAN:1/5', 'SPAN:5 jobs'],
    ['SPAN:Local · big-model · Writer', 'SPAN:', 'SPAN:< 5 jobs', 'SPAN:1 job'],
  ])
  const meter = () => container.querySelector('meter')!
  expect([meter().getAttribute('aria-label'), meter().max, meter().value]).toEqual([
    'Local · big-model · Coder: taken in',
    6,
    5,
  ])
  await userEvent.click(screen.getByRole('button', { name: 'Steps' }))
  expect(bars().map(bar => [bar[1], bar[2]])).toEqual([
    ['METER:', 'SPAN:12 steps'],
    ['SPAN:', 'SPAN:–'],
    ['SPAN:', 'SPAN:< 5 jobs'],
  ])
  expect([meter().getAttribute('aria-label'), meter().max, meter().value]).toEqual([
    'Local · big-model · Coder: steps',
    12.4,
    12.4,
  ])
  await userEvent.click(screen.getByRole('button', { name: 'Cost' }))
  expect(bars().map(bar => bar[1])).toEqual(['SPAN:', 'SPAN:', 'SPAN:'])
  expect(screen.getByRole('button', { name: 'Cost' })).toHaveAttribute('aria-pressed', 'true')
})
