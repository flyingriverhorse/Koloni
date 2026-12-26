import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { expect, test, vi } from 'vitest'
import type { Role, Skill, SkillFound, SkillPreview, SkillRecordRow } from '../api/types'
import { agent } from '../test-fixtures'
import { AgentsPage } from './AgentsPage'
import { SkillsSection } from '../tools/Skills'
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
const role: Role = {
  id: 'r1',
  name: 'Coder',
  description: '',
  instructions: '',
  tools: ['read_file'],
  builtin: true,
  created_by_agent: false,
  models: null,
  provider_id: null,
  model_id: null,
  tier: null,
  tier_min: null,
  tier_max: null,
  kind: 'build',
  enabled: true,
  pick_from: null,
  max_tokens: null,
  effort: null,
  max_effort: null,
  context_window: null,
  mcp: [],
  skills: ['tidy'],
  inside_cli: false,
  knows: [],
  created_at: 't',
  updated_at: 't',
}
/** The role's Tools tab, where its skills are listed (0.1.0-ui: given on the Tools page). */
async function openTools() {
  await userEvent.click(screen.getByRole('tab', { name: 'Tools' }))
}
const handlers = () => ({
  onSave: vi.fn().mockResolvedValue(undefined),
  onCreate: vi.fn().mockResolvedValue(undefined),
  onDelete: vi.fn().mockResolvedValue(undefined),
  onReset: vi.fn().mockResolvedValue(undefined),
  onPatch: vi.fn().mockResolvedValue(undefined),
})
const NEEDS_SHELL = { groups: ['shell'], mcp: [], unknown: ['Task'], tools: { shell: ['run_command'] } }
const row = (over: Partial<SkillRecordRow> = {}): SkillRecordRow => ({
  skill: 'tidy',
  used: 3,
  in_brief: 0,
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

test("a role's skills are listed: one it cannot run says why, and each opens the Tools page on it", async () => {
  const h = handlers()
  const onOpenSkills = vi.fn()
  const ship = skill({ id: 's4', name: 'ship', description: 'Ships it.', needs: NEEDS_SHELL })
  const old = skill({ id: 's5', name: 'old', enabled: false })
  render(
    <AgentsPage
      roles={[{ ...role, skills: ['tidy', 'ship', 'old'] }]}
      picked="r1"
      skills={[skill(), ship, old]}
      onOpenSkills={onOpenSkills}
      {...h}
    />,
  )
  await openTools()
  expect(screen.getByText(/1 of 3 skills/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'tidy, on the Tools page' })).toBeInTheDocument()
  // given, but the role has no shell, or it is off: said, with why
  expect(screen.getByRole('button', { name: 'ship, cannot run here: no shell, on the Tools page' })).toHaveTextContent(
    '⚠ ship',
  )
  expect(
    screen.getByRole('button', { name: 'old, cannot run here: off on the Tools page, on the Tools page' }),
  ).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /^ship/ }))
  expect(onOpenSkills).toHaveBeenCalledWith('ship')
  // nothing is given or taken here: no box, no editor, no window
  expect(screen.queryByRole('checkbox', { name: /^Skill / })).toBeNull()
  expect(screen.queryByLabelText('Skill folder')).toBeNull()
  expect(screen.queryByRole('complementary', { name: /^Skill / })).toBeNull()
  expect(h.onPatch).not.toHaveBeenCalled()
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
  render(<SkillsSection skills={skills} roles={[role]} off={[]} adding={false} onAdding={vi.fn()} {...a} {...over} />)
  return a
}
const jar = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name} `) })
const panel = () => document.querySelector<HTMLElement>('.open-panel')!
const known = (name: RegExp) =>
  within(screen.getByRole('group', { name: 'Who knows this' })).getByRole('button', { name })

test('each jar says who knows its skill: a bee and a name for each, more than two and more than six in words; turned off, unknown, or not to be used yet', () => {
  const roles = ['Coder', 'Tester', 'Debugger', 'Writer', 'Lead', 'Reviewer', 'Researcher', 'Architect'].map(
    (name, at) => ({ ...role, id: `r${at}`, name, skills: at === 0 ? ['one', 'all', 'off', 'shell'] : ['all'] }),
  )
  const named = (name: string, over: Partial<Skill> = {}) => skill({ id: name, name, ...over })
  section(
    [
      named('one'),
      named('all'),
      named('none'),
      named('off', { enabled: false }),
      named('shell', { needs: NEEDS_SHELL }),
      named('release-notes'),
    ],
    actions(),
    { roles },
  )
  const bees = (name: string) => jar(name).querySelectorAll('.bee').length
  expect(jar('One')).toHaveAccessibleName('One Coder')
  expect(bees('One')).toBe(1)
  expect(jar('All')).toHaveAccessibleName('All Coder and 7 more')
  expect(bees('All')).toBe(6)
  expect(jar('None')).toHaveAccessibleName('None No one knows it yet')
  expect(bees('None')).toBe(0)
  // turned off it is empty: no honey, no bee
  expect(jar('Off')).toHaveAccessibleName('Off Turned off')
  expect(bees('Off')).toBe(0)
  expect(jar('Off').querySelector('.jar-shine')).toBeNull()
  expect(jar('One').querySelector('.jar-shine')).not.toBeNull()
  expect(jar('Shell')).toHaveAccessibleName('Shell Coder can’t use it yet')
  expect(bees('Shell')).toBe(0)
  expect(jar('Release notes')).toHaveAttribute('aria-expanded', 'false')
})

test('a jar opens its panel: what it is for, where from, its text, its scripts’ leave and how it did', async () => {
  const records = [
    row(),
    row({ provider_name: 'Qoder', model_id: 'free', agents: 2, used: 0 }),
    row({ provider_name: 'agy', model_id: 'flash', agents: 3, used: 0, in_brief: 3 }),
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
    'tidy, from C:\\skills\\tidy. Read in 3 of 11 jobs in the last 30 days. Given in full in the brief in 3.',
  )
  expect(tidy.getByText('shell')).toBeInTheDocument()
  expect(tidy.getByText('Task (unknown)')).toBeInTheDocument()
  // its text, whole, with its version, licence and files
  await userEvent.click(tidy.getByRole('button', { name: 'Read it' }))
  const text = within(tidy.getByRole('group', { name: 'What tidy says' }))
  expect(text.getByText(/v1\.2 · from C:\\skills\\tidy/)).toBeInTheDocument()
  expect(text.getByText('MIT License')).toBeInTheDocument()
  expect(text.getByText(/Write the least code that works\./)).toBeInTheDocument()
  expect(text.getByText('SKILL.md, LICENSE, scripts/check.py')).toBeInTheDocument()
  await userEvent.click(tidy.getByRole('button', { name: 'Close it' }))
  expect(tidy.queryByRole('group', { name: 'What tidy says' })).toBeNull()
  // how it did, by model and role, from five jobs; one never read is said so
  await userEvent.click(tidy.getByRole('button', { name: 'How it did' }))
  expect(tidy.getByText('5/6')).toBeInTheDocument()
  expect(tidy.getAllByText('< 5 jobs')).toHaveLength(2)
  expect(tidy.getByText('given, not read')).toBeInTheDocument()
  // R190: one that could not read it was given it whole in its brief: said so, not “not read”
  expect(tidy.getByText('given in full in its brief in 3 of 3')).toBeInTheDocument()
  // its scripts: named, and what a yes to them is
  const free = tidy.getByRole('radio', { name: 'Run without asking' })
  expect(free).toBeChecked()
  expect(free).toHaveAccessibleDescription(
    /^Saying yes to this is agreeing to run them\..* go to the judge too, told so\.$/,
  )
  expect(tidy.getByText('scripts/check.py')).toBeInTheDocument()
  await userEvent.click(tidy.getByRole('radio', { name: 'A second model looks at each run first' }))
  expect(a.onSkillLeave).toHaveBeenCalledWith('s1', false)
  await userEvent.click(tidy.getByRole('button', { name: 'Turn off' }))
  expect(a.onSkillOn).toHaveBeenCalledWith('s1', false)
  // one without scripts asks nothing of them; pressed again, its jar closes
  await userEvent.click(jar('Notes'))
  expect(screen.queryByRole('radio')).toBeNull()
  await userEvent.click(jar('Notes'))
  expect(panel()).toBeNull()
})

test('where the record cannot be read, the panel says so and names no number', async () => {
  section(
    [skill()],
    { ...actions(), onSkillRecord: vi.fn().mockRejectedValue(new Error('down')) },
    { picked: 'skill:tidy' },
  )
  await userEvent.click(screen.getByRole('button', { name: 'How it did' }))
  expect(await screen.findByText('The record could not be read: down')).toBeInTheDocument()
  expect(panel()).not.toHaveTextContent('30 days')
})

test('a role is taught a skill or has it taken away in the panel, and one that lacks a group it asks for is given that group', async () => {
  const onPatchRole = vi.fn().mockResolvedValue(undefined)
  const writer = { ...role, id: 'r2', name: 'Writer', tools: ['read_file', 'run_command'], skills: [] }
  section([skill({ needs: NEEDS_SHELL })], actions(), { roles: [role, writer], picked: 'skill:tidy', onPatchRole })
  // Coder has it but no shell: it says why, and can be taken away or given shell
  const coder = known(/^Coder/)
  expect(coder).toHaveAttribute('aria-pressed', 'true')
  expect(coder).toHaveAccessibleName('Coder (no shell)')
  await userEvent.click(screen.getByRole('button', { name: 'Give Coder shell' }))
  expect(onPatchRole).toHaveBeenLastCalledWith('r1', { tools: ['read_file', 'run_command'] })
  await userEvent.click(coder)
  expect(onPatchRole).toHaveBeenLastCalledWith('r1', { skills: [] })
  // the others are there when asked for: Writer can use it
  expect(screen.queryByRole('button', { name: 'Writer' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Teach it to others' }))
  await userEvent.click(known(/^Writer/))
  expect(onPatchRole).toHaveBeenLastCalledWith('r2', { skills: ['tidy'] })
  expect(screen.queryByRole('button', { name: 'Give Writer shell' })).toBeNull()
})

test('a skill that asks for a server switched off cannot be used by a role that has the server', () => {
  const hub = skill({ needs: { groups: [], mcp: ['hub'], unknown: [], tools: {} } })
  section([hub], actions(), {
    roles: [{ ...role, mcp: ['hub'] }],
    serversOff: ['hub'],
    picked: 'skill:tidy',
    onPatchRole: vi.fn(),
  })
  expect(known(/^Coder/)).toHaveAccessibleName('Coder (no MCP server hub)')
})

test('a role that cannot run a skill it has not got cannot be taught it until it can', () => {
  section([skill({ needs: NEEDS_SHELL })], actions(), {
    roles: [{ ...role, skills: [] }],
    picked: 'skill:tidy',
    onPatchRole: vi.fn(),
  })
  // (no one knows it: every role is there at once)
  expect(known(/^Coder/)).toHaveAttribute('aria-pressed', 'false')
  expect(known(/^Coder/)).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Give Coder shell' })).toBeEnabled()
})

test('a ready skill is read from GitHub and shown, then added and taught to its role', async () => {
  const onPatchRole = vi.fn().mockResolvedValue(undefined)
  const a = actions()
  a.onPreviewSkill.mockResolvedValue(shown({ name: 'test-driven-development', source: 'https://github.com/o/s@abc' }))
  a.onAddSkill.mockResolvedValue(skill({ id: 's2', name: 'test-driven-development' }))
  section([], a, { onPatchRole })
  expect(screen.getByText('The shelf is empty')).toBeInTheDocument()
  expect(screen.getByText('Writes the test first, then the code')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add Test driven development' }))
  expect(a.onPreviewSkill).toHaveBeenCalledWith({
    github: 'https://github.com/obra/superpowers/tree/main/skills/test-driven-development',
  })
  // read, not added: its licence, files, scripts and what is not copied are there first
  const teach = await screen.findByRole('button', { name: 'Teach it to the Coder' })
  expect(a.onAddSkill).not.toHaveBeenCalled()
  expect(screen.getByText('MIT License')).toBeInTheDocument()
  expect(screen.getByText('.env')).toBeInTheDocument()
  expect(screen.getByText('Show SKILL.md')).toBeInTheDocument()
  expect(screen.getByText('Show scripts/check.py')).toBeInTheDocument()
  await userEvent.click(screen.getByLabelText('Run the scripts of test-driven-development without asking'))
  await userEvent.click(teach)
  // from the commit it was read at, with the user's word on its scripts
  expect(a.onAddSkill).toHaveBeenCalledWith({ github: 'https://github.com/o/s@abc' }, false, 'sum', false)
  expect(onPatchRole).toHaveBeenCalledWith('r1', { skills: ['tidy', 'test-driven-development'] })
})

test('a ready skill that cannot be read says why and adds nothing; without its role it is only added; Cancel puts it away', async () => {
  const a = actions()
  a.onPreviewSkill.mockRejectedValueOnce(new Error('GitHub could not be reached'))
  const onPatchRole = vi.fn()
  section([], a, { onPatchRole })
  const add = () => screen.getByRole('button', { name: 'Add Systematic debugging' })
  await userEvent.click(add())
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Systematic debugging was not added: GitHub could not be reached',
  )
  await userEvent.click(add())
  await userEvent.click(await screen.findByRole('button', { name: 'Cancel' }))
  expect(a.onAddSkill).not.toHaveBeenCalled()
  expect(add()).toHaveFocus()
  // (this KOLONİ has no Debugger)
  await userEvent.click(add())
  await userEvent.click(await screen.findByRole('button', { name: 'Add skill' }))
  expect(a.onAddSkill).toHaveBeenCalled()
  expect(onPatchRole).not.toHaveBeenCalled()
})

test('a ready skill its role cannot run, or that it could not be taught, says so at the jar', async () => {
  const add = async (over: Partial<Skill>, onPatchRole: () => Promise<void>) => {
    const made = skill({ id: 's2', name: 'test-driven-development', ...over })
    const a = actions()
    a.onPreviewSkill.mockResolvedValue(shown({ name: made.name }))
    a.onAddSkill.mockResolvedValue(made)
    const props = { roles: [role], off: ['run_command'], adding: false, onAdding: vi.fn(), ...a, onPatchRole }
    const { rerender, unmount } = render(<SkillsSection skills={[]} {...props} />)
    await userEvent.click(screen.getByRole('button', { name: 'Add Test driven development' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Teach it to the Coder' }))
    rerender(<SkillsSection skills={[made]} {...props} />)
    expect(await within(panel()).findByRole('alert')).toHaveTextContent(/^It is on the shelf, but the Coder was not/)
    expect(jar('Test driven development')).toHaveTextContent('Not taught to the Coder')
    const said = within(panel()).getByRole('alert').textContent
    unmount()
    return said
  }
  const onPatchRole = vi.fn().mockRejectedValue(new Error('down'))
  expect(await add({ needs: NEEDS_SHELL }, onPatchRole)).toContain('was not taught it: it has no shell')
  expect(onPatchRole).not.toHaveBeenCalled()
  expect(await add({}, onPatchRole)).toContain('was not taught it: down')
})

test('the search finds the ready skills and those on the shelf, and says when there is none', async () => {
  const kept = skill({ name: 'test-driven-development' })
  const props = { roles: [role], off: [], adding: false, onAdding: vi.fn(), ...actions() }
  const { rerender } = render(<SkillsSection skills={[kept]} {...props} wanted="review" />)
  const offers = () => screen.queryAllByRole('button', { name: /^Add / }).map(button => button.ariaLabel)
  expect(offers()).toEqual(['Add Requesting code review', 'Add Receiving code review'])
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
  expect(replace).toHaveAccessibleDescription(/is kept already: this replaces it, and the roles that have it keep it/)
  await userEvent.click(replace)
  expect(a.onAddSkill).toHaveBeenCalledWith({ folder: 'C:\\skills\\tidy' }, true, 'sum', true)
})

test('a skill is removed only on a yes, and the focus goes to the jar beside it', async () => {
  const a = section([skill(), skill({ id: 's3', name: 'notes' })], actions(), { picked: 'skill:tidy' })
  // B-337: KOLONİ's own question in the panel, never the browser's.
  const asked = () =>
    screen.getByRole('alertdialog', {
      name: 'Remove the skill tidy? Every role that has it loses it, and KOLONİ’s copy of it is removed. It cannot be undone.',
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
    'Saying yes to this is agreeing to run them. Any other command goes to Full auto’s judge as before, and once a ' +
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

test('an agent’s Details name the skills of its role it is not given, and why, a comma between; none left out, no line', () => {
  const coder = agent('r', 'running', {
    role_name: 'Researcher',
    skills: { given: [], left_out: { ship: 'no shell', tidy: 'not for this CLI' }, in_brief: [] },
  })
  const { rerender } = render(<LeftOut agent={coder} />)
  expect(screen.getByText(/left out/)).toHaveTextContent('Skills: ship (no shell), tidy (not for this CLI) left out')
  rerender(<LeftOut agent={agent('r', 'running', { role_name: 'Researcher' })} />)
  expect(screen.queryByText(/left out/)).toBeNull()
})

test('a skill’s bars: where each ran, what it measures in words, and how it was given - read, in its brief, or neither', async () => {
  const rows = [
    row({ agents: 6, taken_in: 5, used: 2, in_brief: 3, steps: 12.4, cost: null }),
    row({
      role_name: 'Tester',
      provider_name: null,
      model_id: null,
      agents: 5,
      taken_in: 1,
      used: 4,
      in_brief: 0,
      steps: null,
      cost: null,
    }),
    row({ role_name: 'Writer', agents: 2, used: 0, in_brief: 0 }),
  ]
  const { container } = render(<SkillBars rows={rows} />)
  const bars = () =>
    Array.from(container.querySelectorAll('.skill-bar'), bar =>
      Array.from(bar.children, cell => `${cell.tagName}:${cell.textContent}`),
    )
  const classes = () => Array.from(container.querySelectorAll('.skill-bar'), bar => bar.className)
  expect(classes()).toEqual(['skill-bar', 'skill-bar', 'skill-bar skill-bar-given'])
  expect(bars()).toEqual([
    [
      'SPAN:Local · big-model · Coder',
      'METER:',
      'SPAN:5/6',
      'SPAN:read in 2 of 6 · given in full in its brief in 3 of 6',
    ],
    ['SPAN:a provider not on record · a model not on record · Tester', 'METER:', 'SPAN:1/5', 'SPAN:read in 4 of 5'],
    ['SPAN:Local · big-model · Writer', 'SPAN:', 'SPAN:< 5 jobs', 'SPAN:given, not read'],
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
