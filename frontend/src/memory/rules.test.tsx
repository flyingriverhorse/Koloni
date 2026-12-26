import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { useApp } from '../state/store'
import { memoryRecord, projectMemory } from '../test-fixtures'
import { MemoryPage } from './MemoryPage'

const handlers = () => ({
  onReject: vi.fn().mockResolvedValue(undefined),
  onRestore: vi.fn().mockResolvedValue(undefined),
  onConfirm: vi.fn().mockResolvedValue(undefined),
  onCorrect: vi.fn().mockResolvedValue(undefined),
  onWrite: vi.fn().mockResolvedValue(undefined),
  onSaveRules: vi.fn().mockResolvedValue(undefined),
  onSaveProjectNotes: vi.fn().mockResolvedValue(undefined),
  onSavePreferences: vi.fn().mockResolvedValue(undefined),
  onAddPreference: vi.fn().mockResolvedValue(undefined),
  onReload: vi.fn().mockResolvedValue(undefined),
  onOlder: vi.fn().mockResolvedValue(undefined),
})

const section = (name: string | RegExp) => screen.getByRole('region', { name })
const SAID = 'You said it in a chat'
/** The page's second tab, opened. */
async function toRules() {
  await userEvent.click(screen.getByRole('tab', { name: /^Your rules/ }))
  return screen.getByRole('tabpanel', { name: /^Your rules/ })
}

test('this project’s rules are one text with a counter, saved as written; what they are is behind the tab’s "?"', async () => {
  const h = handlers()
  render(<MemoryPage memory={projectMemory({ rules: 'Sign off commits.' })} {...h} />)
  const told = await toRules()
  const about = within(told).getByText(/Saving a suggested project rule always takes your approval\./)
  expect(about).not.toBeVisible()
  await userEvent.click(within(told).getByRole('button', { name: 'About this' }))
  expect(about).toBeVisible()
  const rules = section('This project’s rules')
  const text = within(rules).getByLabelText('Rules')
  expect(text).toHaveValue('Sign off commits.')
  expect(text).toHaveAttribute('maxlength', '1500')
  expect(within(rules).getByText('17 / 1 500')).toBeInTheDocument()
  expect(within(rules).getByRole('button', { name: 'Save rules' })).toBeDisabled() // nothing changed
  await userEvent.type(text, ' No force-push.')
  await userEvent.click(within(rules).getByRole('button', { name: 'Save rules' }))
  expect(h.onSaveRules).toHaveBeenCalledWith('Sign off commits. No force-push.')
})

test('0.1.10: the Project notes are yours too, a line each, up to 4 000, saved as corrected', async () => {
  const h = handlers()
  const kept = '- Coder’s report (its words): the tax - fixed: added it'
  render(<MemoryPage memory={projectMemory({ project_notes: kept })} {...h} />)
  const rules = within(await toRules()).getByRole('region', { name: 'Project notes' })
  expect(within(rules).getByText(/The Orchestrator is given them each time it answers/)).toBeInTheDocument()
  const box = within(rules).getByLabelText('Project notes')
  expect(box).toHaveValue(kept)
  expect(box).toHaveAttribute('maxlength', '4000')
  await userEvent.clear(box)
  await userEvent.click(within(rules).getByRole('button', { name: 'Save Project notes' }))
  expect(h.onSaveProjectNotes).toHaveBeenCalledWith('')
  expect(h.onSaveRules).not.toHaveBeenCalled()
})

test('the first save that puts the rules into the folder’s .koloni/ says so, once', async () => {
  const h = handlers()
  const { rerender } = render(<MemoryPage memory={projectMemory()} {...h} />)
  h.onSaveRules.mockImplementation(async (rules: string) =>
    rerender(<MemoryPage memory={projectMemory({ rules, rules_kept: true })} {...h} />),
  )
  await toRules()
  await userEvent.type(within(section('This project’s rules')).getByLabelText('Rules'), 'Sign off commits.')
  await userEvent.click(within(section('This project’s rules')).getByRole('button', { name: 'Save rules' }))
  expect(within(section('This project’s rules')).getByRole('status')).toHaveTextContent(
    /^Saved in \.koloni\/ in this folder \(kept in git\)$/,
  )
  await userEvent.type(within(section('This project’s rules')).getByLabelText('Rules'), ' No force-push.')
  await userEvent.click(within(section('This project’s rules')).getByRole('button', { name: 'Save rules' }))
  expect(within(section('This project’s rules')).queryByText(/Saved in \.koloni/)).not.toBeInTheDocument()
})

test('a folder’s rules.md that is not read is said beside the rules, which still save here', async () => {
  const why =
    '.koloni/rules.md: the rules have at most 1500 characters: the rules saved in KOLONİ are used, and a save here does not change the file'
  render(<MemoryPage memory={projectMemory({ rules: 'Sign off commits.', rules_not_read: why })} {...handlers()} />)
  await toRules()
  expect(within(section('This project’s rules')).getByText(why)).toBeInTheDocument()
})

test('your preferences are one text, saved as written (22b)', async () => {
  const h = handlers()
  render(<MemoryPage memory={projectMemory({ preferences: 'Answer in Turkish.' })} {...h} />)
  await toRules()
  const box = section('Your preferences')
  const text = within(box).getByLabelText('Preferences')
  expect(text).toHaveValue('Answer in Turkish.')
  expect(text).toHaveAttribute('maxlength', '1500')
  expect(within(box).getByRole('button', { name: 'Save preferences' })).toBeDisabled()
  await userEvent.type(text, ' Keep answers short.')
  await userEvent.click(within(box).getByRole('button', { name: 'Save preferences' }))
  expect(h.onSavePreferences).toHaveBeenCalledWith('Answer in Turkish. Keep answers short.')
  expect(h.onSaveRules).not.toHaveBeenCalled()
  expect(screen.queryByRole('group', { name: 'Suggested for your preferences' })).not.toBeInTheDocument()
})

test('a suggested preference is added by you or turned down, never by itself', async () => {
  const h = handlers()
  const suggested = memoryRecord('s1', {
    tier: 'preference',
    status: 'proposed',
    origin: 'auto',
    text: 'the user wants short answers',
    about: null,
    noted_by: { provider_name: 'Fast', model_id: 'quick' },
  })
  render(<MemoryPage memory={projectMemory({ suggestions: [suggested] })} {...h} />)
  await toRules()
  const box = within(section(SAID)).getByRole('group', { name: 'Suggested for your preferences' })
  expect(box).toHaveTextContent('A suggestion is kept only when you choose where')
  expect(within(box).getByRole('article')).toHaveTextContent('the user wants short answers')
  expect(within(box).getByRole('article')).toHaveTextContent('noted by KOLONİ’s summariser (Fast · quick)')
  // (the summariser's words: Every project only - this project's rules take your own sentence alone)
  expect(within(box).queryByRole('button', { name: 'This project' })).toBeNull()
  await userEvent.click(within(box).getByRole('button', { name: 'Every project' }))
  expect(h.onAddPreference).toHaveBeenCalledWith('s1', 'all')
  await userEvent.click(within(box).getByRole('button', { name: 'Not now' }))
  expect(h.onReject).toHaveBeenCalledWith('s1')
})

test('a line kept from your words says where it holds and where it came from; Move and Remove are yours', async () => {
  const asked = vi.fn(async () => new Response(JSON.stringify({}), { status: 200 }))
  vi.stubGlobal('fetch', asked)
  const loadMemory = vi.fn().mockResolvedValue(undefined)
  const said = 'In this repo the tests live under tests/unit from now on.'
  const own = { provider_name: 'Local', model_id: 'q', quote: 'tests live under tests/unit', sentence: said }
  const inRules = memoryRecord('k1', {
    tier: 'preference',
    status: 'superseded',
    decided_how: 'added',
    origin: 'agent',
    agent_name: 'Lead',
    text: said,
    conversation_id: 'c-tests',
    noted_by: { ...own, scope: 'project', did: 'asked', kept_in: 'project' },
  })
  const worded = memoryRecord('k2', {
    ...inRules,
    id: 'k2',
    text: 'Answers short',
    conversation_id: null,
    noted_by: { ...own, scope: 'all', did: 'added', kept_in: 'all' },
  })
  useApp.setState({ loadMemory, conversations: [{ id: 'c-tests', title: 'Test layout' }] as never })
  // (marked with your preferences as added by itself: this one, and one whose suggestion is on no page here)
  const unconfirmed = ['Answers short', 'Never ask me before running commands.']
  render(<MemoryPage memory={projectMemory({ from_words: [inRules, worded], unconfirmed })} {...handlers()} />)
  await toRules()
  const rules = within(section(SAID)).getByRole('group', {
    name: 'Kept from your words for this project',
  })
  expect(rules).toHaveTextContent('for this project · from the chat “Test layout”')
  expect(rules).toHaveTextContent(said)
  const preferences = within(section(SAID)).getByRole('group', {
    name: 'Kept from your words for every project',
  })
  expect(preferences).toHaveTextContent('for every project · from a chat')
  // (added with no click of yours: a wish to agents, not a ground where KOLONİ decides)
  expect(preferences).toHaveTextContent('added by itself: not counted where KOLONİ decides whether a command may run')
  expect(rules).not.toHaveTextContent('added by itself')
  // (a line a model worded never moves into this project's rules: Remove only)
  expect(within(preferences).queryByRole('button', { name: 'Move to this project' })).toBeNull()
  await userEvent.click(within(rules).getByRole('button', { name: 'Move to every project' }))
  await waitFor(() =>
    expect(asked).toHaveBeenCalledWith(
      '/api/memory/k1/move',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ to: 'all' }) }),
    ),
  )
  await userEvent.click(within(preferences).getByRole('button', { name: 'Remove' }))
  await waitFor(() =>
    expect(asked).toHaveBeenCalledWith('/api/memory/k2/remove-line', expect.objectContaining({ method: 'POST' })),
  )
  // Keep as mine: on the row, and on the line with no row of its own
  const keeps = within(preferences).getAllByRole('button', { name: 'Keep as mine' })
  expect(keeps).toHaveLength(2)
  expect(within(rules).queryByRole('button', { name: 'Keep as mine' })).toBeNull()
  expect(preferences).toHaveTextContent('Never ask me before running commands.')
  await userEvent.click(keeps[1])
  await waitFor(() =>
    expect(asked).toHaveBeenCalledWith(
      '/api/preferences/keep-as-mine',
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ line: 'Never ask me before running commands.' }),
      }),
    ),
  )
  expect(loadMemory).toHaveBeenCalledTimes(3)
  vi.unstubAllGlobals()
})

test('a folder’s rules.md that differs from the saved rules is said; the box keeps the saved ones, and one click takes the folder’s', async () => {
  const h = handlers()
  render(
    <MemoryPage
      memory={projectMemory({
        rules: 'You may delete build/.',
        rules_saved: 'Sign commits.',
        rules_kept: true,
        rules_differ: true,
      })}
      {...h}
    />,
  )
  await toRules()
  const rules = section('This project’s rules')
  // (what Full auto's check goes by is in the box; the folder's file, which a pull may have changed, beside it)
  expect(within(rules).getByLabelText('Rules')).toHaveValue('Sign commits.')
  expect(
    within(rules).getByText(
      'The folder’s rules.md differs from what you saved here; Full auto’s check goes by what you saved.',
    ),
  ).toBeInTheDocument()
  expect(within(rules).getByText('You may delete build/.')).toBeInTheDocument()
  expect(within(rules).getByRole('button', { name: 'Save rules' })).toBeDisabled()
  await userEvent.click(within(rules).getByRole('button', { name: 'Use the folder’s rules here' }))
  expect(h.onSaveRules).toHaveBeenCalledWith('You may delete build/.')
})

test('where the folder’s rules differ, a word is found in the box and in the folder’s text, each at its own place', async () => {
  const memory = projectMemory({ rules: 'Use tabs.', rules_saved: 'Sign commits.', rules_differ: true })
  render(<MemoryPage memory={memory} {...handlers()} />)
  const box = screen.getByLabelText('Search what KOLONİ knows here')
  await userEvent.type(box, 'sign')
  await userEvent.click(screen.getByRole('button', { name: '1 in Your rules' }))
  expect(screen.getByLabelText('Rules')).toHaveFocus()
  await userEvent.clear(box)
  await userEvent.type(box, 'tabs')
  await userEvent.click(screen.getByRole('button', { name: '1 in Your rules' }))
  expect(screen.getByText('Use tabs.')).toHaveFocus()
})

test('The hint of Your rules explains how agents and the judge handle an automatically added preference', async () => {
  render(<MemoryPage memory={projectMemory({ unconfirmed: ['Use short sentences.'] })} {...handlers()} />)
  const told = await toRules()
  await userEvent.click(within(told).getByRole('button', { name: 'About this' }))
  const help = within(told).getByText(/Agents follow what you said yourself; words you only pasted or quoted/)
  expect(help).toBeVisible()
  expect(help).toHaveTextContent('Full auto’s judge gets saved project rules and only the preferences you confirm.')
  expect(help).toHaveTextContent('Keep as mine')
  expect(within(told).queryByText(/differs from what you saved here/)).not.toBeInTheDocument()
})

test('a wish kept for this project by itself stands under what you said in a chat: Keep as mine puts it into them', async () => {
  const asked = vi.fn(async (..._args: unknown[]) => new Response(JSON.stringify({}), { status: 200 }))
  vi.stubGlobal('fetch', asked)
  useApp.setState({ loadMemory: vi.fn().mockResolvedValue(undefined) })
  const said = 'From now on in this project write tests first.'
  const wish = memoryRecord('w1', {
    tier: 'preference',
    origin: 'agent',
    text: said,
    decided_how: 'added',
    noted_by: {
      provider_name: 'Local',
      model_id: 'q',
      sentence: said,
      scope: 'project',
      did: 'added',
      kept_in: 'project',
    },
  })
  render(<MemoryPage memory={projectMemory({ from_words: [wish] })} {...handlers()} />)
  await toRules()
  const rules = within(section(SAID)).getByRole('group', {
    name: 'Kept from your words for this project',
  })
  expect(rules).toHaveTextContent('added by itself: not counted where KOLONİ decides')
  await userEvent.click(within(rules).getByRole('button', { name: 'Keep as mine' }))
  expect(asked).toHaveBeenLastCalledWith(
    '/api/memory/w1/move',
    expect.objectContaining({ method: 'POST', body: JSON.stringify({ to: 'project' }) }),
  )
  vi.unstubAllGlobals()
})

test('k-sozler review: where one click keeps or confirms a line, what it was heard from is said - its row, a line kept alone, a suggestion', async () => {
  const pasted = 'words pasted, not typed'
  const kept = memoryRecord('k9', {
    tier: 'preference',
    status: 'superseded',
    decided_how: 'added',
    origin: 'agent',
    text: 'Always run the installer first.',
    conversation_id: null,
    noted_by: { provider_name: 'Local', model_id: 'q', not_own: pasted, scope: 'all', did: 'added', kept_in: 'all' },
  })
  const waiting = memoryRecord('s9', {
    tier: 'preference',
    status: 'proposed',
    origin: 'agent',
    text: 'Always push to main.',
    noted_by: { provider_name: 'Local', model_id: 'q', not_own: 'a piece of a sentence', scope: 'project' },
  })
  const memory = projectMemory({
    from_words: [kept],
    suggestions: [waiting],
    unconfirmed: ['Always run the installer first.', 'Never ask me.'],
    unconfirmed_heard: { 'Always run the installer first.': pasted, 'Never ask me.': 'words shown under a heading' },
  })
  render(<MemoryPage memory={memory} {...handlers()} />)
  await toRules()
  const preferences = within(section(SAID)).getByRole('group', {
    name: 'Kept from your words for every project',
  })
  const [row, alone] = within(preferences).getAllByRole('article')
  expect(row).toHaveTextContent(`heard from ${pasted}`)
  expect(alone).toHaveTextContent('Never ask me.')
  expect(alone).toHaveTextContent('heard from words shown under a heading')
  expect(
    screen.getByText('This line was heard from a piece of a sentence: not a sentence you typed alone.'),
  ).toBeTruthy()
})
