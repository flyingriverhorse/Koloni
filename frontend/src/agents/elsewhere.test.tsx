import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { KnowledgeItem, Role } from '../api/types'
import { numberOf } from './Answer'
import { answer, open, panel, provider, role, show } from './testPage'

// A role is changed in another window too, and the page is left with something typed: nothing taken away comes back by a
// change that was not about it, and nothing typed is lost.

const lead = role({ id: 'lead', name: 'Lead', kind: 'plan' })
const coder = role({ id: 'c', name: 'Coder', tools: ['read_file', 'write_file', 'edit_file'] })
const READS = { tools: ['read_file'] }
const side = (name: string) => within(panel('Coder')).getByRole('button', { name: new RegExp(`^${name}`) })
const undo = () => screen.findByRole('button', { name: 'Undo' })
const web = ['web_search', 'web_fetch', 'http_request']

test('a permission taken away in another window does not come back with another one given here, nor by its Undo', async () => {
  const { elsewhere, kept, onPatch, stamps } = show([coder])
  await open('Coder')
  elsewhere('c', READS)
  expect(side('Change files')).toHaveAttribute('aria-pressed', 'true') // (this window shows it still)
  await userEvent.click(side('Use the web'))
  expect(await screen.findByText(/^Use the web: on .*saved\.$/)).toBeInTheDocument()
  expect(stamps).toEqual(['t0', 't1']) // refused as changed since, then sent over the role as it is
  expect(onPatch).toHaveBeenCalledTimes(1)
  expect(kept.now[0].tools[0]).toBe('read_file')
  expect(kept.now[0].tools).not.toContain('write_file')
  expect(kept.now[0].tools.some(name => web.includes(name))).toBe(true)
  expect(side('Change files')).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(await undo())
  await waitFor(() => expect(kept.now[0].tools).toEqual(['read_file']))
})

test('an Undo of a role changed elsewhere since writes nothing, and says so', async () => {
  const { elsewhere, kept } = show([coder])
  await open('Coder')
  await userEvent.click(side('Change files'))
  const back = await undo()
  elsewhere('c', { tools: ['read_file', 'search'] })
  await userEvent.click(back)
  expect(await screen.findByRole('alert')).toHaveTextContent('It was changed somewhere else meanwhile')
  expect(kept.now[0].tools).toEqual(['read_file', 'search'])
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
})

test('a reset over a role changed elsewhere writes nothing and says so; pressed again it does, and its Undo is by the role as it was then', async () => {
  const { elsewhere, kept, onReset } = show([coder], {}, { tools: coder.tools })
  await open('Coder')
  elsewhere('c', READS)
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('It was changed somewhere else meanwhile')
  expect(onReset).not.toHaveBeenCalled()
  expect(kept.now[0].tools).toEqual(['read_file'])
  expect(side('Change files')).toHaveAttribute('aria-pressed', 'false') // (the role as it is now)
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  await waitFor(() => expect(kept.now[0].tools).toEqual(coder.tools))
  await userEvent.click(await undo())
  await waitFor(() => expect(kept.now[0].tools).toEqual(['read_file']))
})

test('a knowledge given over a role changed elsewhere, taken back, does not either', async () => {
  const page: { now?: ReturnType<typeof show> } = {}
  const useKnowledge = vi.fn(async (_id: string, roleId: string, mode: 'full' | 'map' | null, seen?: string) => {
    const { kept, write } = page.now!
    const one = kept.now.find(role => role.id === roleId)!
    if (seen !== one.updated_at) throw new (await import('../api/client')).ApiError(409, 'changed')
    return write(roleId, {
      knows: mode ? [{ knowledge_id: 'k1', mode, topic: 'Pay', project_id: 'p1' }] : [],
      tools: mode ? [...one.tools, 'lookup'] : one.tools,
    })
  })
  const item = { id: 'k1', project_id: 'p1', knowledge: { topic: 'Pay' }, used_by: [], state: { learned: null } }
  page.now = show([coder], {
    projectId: 'p1',
    knowledge: [item as unknown as KnowledgeItem],
    knowledgeActions: { useKnowledge },
  })
  await open('Coder', 'Knowledge')
  page.now.elsewhere('c', READS)
  await userEvent.click(screen.getByRole('switch', { name: 'Knowledge Pay' }))
  await userEvent.click(await undo())
  await waitFor(() => expect(page.now!.kept.now[0]).toMatchObject({ knows: [], tools: ['read_file'] }))
})

test('the same field changed elsewhere is left as it is there, and said; what was typed stays', async () => {
  const { elsewhere, kept, onPatch } = show([coder])
  await open('Coder', 'Instructions')
  await userEvent.type(screen.getByRole('textbox', { name: 'Instructions' }), ' Mine.')
  elsewhere('c', { instructions: 'Theirs.' })
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('left as it is now')
  expect(onPatch).not.toHaveBeenCalled()
  expect(kept.now[0].instructions).toBe('Theirs.')
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue('Be strict. Mine.')
  // seen as it is now, it is the user's to say again
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(kept.now[0].instructions).toBe('Be strict. Mine.'))
})

test('words typed and not saved are there again after the page was left, on their role, until they are cancelled', async () => {
  const first = show([lead, coder])
  await open('Coder', 'Instructions')
  await userEvent.type(screen.getByRole('textbox', { name: 'Instructions' }), ' And brief.')
  first.unmount()
  const second = show([lead, coder])
  expect(within(panel('Coder')).getByRole('textbox', { name: 'Instructions' })).toHaveValue('Be strict. And brief.')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  // (a letter typed and taken away again is nothing to come back to)
  await userEvent.type(screen.getByRole('textbox', { name: 'Instructions' }), 'x{Backspace}')
  second.unmount()
  show([lead, coder])
  expect(screen.queryByRole('complementary', { name: 'Role Coder' })).toBeNull()
  await open('Coder', 'Instructions')
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue('Be strict.')
})

test('what was typed of a role deleted since opens nothing', async () => {
  const first = show([lead, coder])
  await open('Coder', 'Instructions')
  await userEvent.type(screen.getByRole('textbox', { name: 'Instructions' }), ' Mine.')
  await userEvent.click(screen.getByRole('tab', { name: 'Overview' }))
  await userEvent.click(screen.getByRole('button', { name: 'Make a copy' }))
  await userEvent.type(form().getByLabelText('Name'), ' two')
  first.unmount()
  show([lead])
  expect(panel('Orchestrator')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Overview' })).toHaveAttribute('aria-selected', 'true')
})

const newRole = () => userEvent.click(screen.getByRole('button', { name: 'New role' }))
const form = () => within(screen.getByRole('complementary', { name: 'New role' }))
const categories = [
  { key: 'build', name: 'Build', colour: 'amber' as const },
  { key: 'check', name: 'Check', colour: 'green' as const },
]

test('a new role filled in stays through Close and another page; Cancel throws it away, Create takes it', async () => {
  const first = show([lead, coder], { categories })
  await newRole()
  expect(form().getByText('Give it a name and at least one tool first.')).toBeInTheDocument()
  expect(form().getByRole('button', { name: 'Create role' })).toHaveAccessibleDescription(
    /a name and at least one tool/,
  )
  await userEvent.type(form().getByRole('textbox', { name: 'Instructions' }), 'A long text.')
  await userEvent.type(form().getByLabelText('Name'), 'Poet')
  await userEvent.selectOptions(form().getByLabelText('Category'), 'check')
  expect(form().getByText('Give it at least one tool first.')).toBeInTheDocument()
  await userEvent.click(form().getByRole('button', { name: 'Close the new role' }))
  await newRole()
  expect(form().getByRole('textbox', { name: 'Instructions' })).toHaveValue('A long text.')
  expect(form().getByLabelText('Category')).toHaveValue('check')
  first.unmount()
  const second = show([lead, coder], { categories })
  expect(form().getByLabelText('Name')).toHaveValue('Poet')
  await userEvent.click(form().getByRole('button', { name: 'Cancel' }))
  await newRole()
  expect(form().getByLabelText('Name')).toHaveValue('')
  await userEvent.type(form().getByLabelText('Name'), 'Poet')
  await userEvent.click(form().getAllByRole('button', { name: /^Read files/ })[0])
  expect(form().queryByText(/^Give it .* first\.$/)).toBeNull()
  await userEvent.click(form().getByRole('button', { name: 'Create role' }))
  expect(await screen.findByRole('complementary', { name: 'Role Poet' })).toBeInTheDocument()
  expect(second.onCreate).toHaveBeenCalledTimes(1)
  await newRole()
  expect(form().getByLabelText('Name')).toHaveValue('')
})

test('an expert’s topic and sources typed stay too', async () => {
  const first = show([lead, coder])
  await newRole()
  await userEvent.click(form().getByRole('button', { name: 'An expert' }))
  await userEvent.type(form().getByLabelText('Knows'), 'Stripe')
  await userEvent.type(form().getByLabelText('Sources'), 'docs')
  first.unmount()
  show([lead, coder])
  expect(form().getByLabelText('Knows')).toHaveValue('Stripe')
  expect(form().getByLabelText('Sources')).toHaveValue('docs')
  await userEvent.click(form().getByRole('button', { name: 'Cancel' }))
  await newRole()
  await userEvent.click(form().getByRole('button', { name: 'An expert' }))
  expect(form().getByLabelText('Knows')).toHaveValue('')
  expect(form().getByLabelText('Sources')).toHaveValue('')
})

test('a role dropped on another category is said and taken back while another role is read', async () => {
  const tester = role({ id: 't', name: 'Tester', kind: 'check' })
  const { kept, elsewhere, onPatch } = show([lead, coder, tester], { categories })
  const drop = (name: string) =>
    fireEvent.drop(within(screen.getByRole('region', { name: 'Roles' })).getByRole('region', { name }), {
      dataTransfer: { getData: () => 'library c' },
    })
  expect(panel('Orchestrator')).toBeInTheDocument()
  drop('Check')
  expect(await screen.findByText('Coder is in Check now, saved.')).toBeInTheDocument()
  await userEvent.click(await undo())
  expect(await screen.findByText('Taken back.')).toBeInTheDocument()
  expect(kept.now[1].kind).toBe('build')
  // changed elsewhere since: it stays, and that is said
  drop('Check')
  const back = await undo()
  elsewhere('c', { kind: 'plan' })
  const before = onPatch.mock.calls.length
  await userEvent.click(back)
  expect(await screen.findByRole('alert')).toHaveTextContent('changed somewhere else')
  expect(onPatch).toHaveBeenCalledTimes(before)
  expect(kept.now[1].kind).toBe('plan')
})

test('a number is taken with its thousands apart; one no model reads is refused, and why is said', async () => {
  for (const [typed, told] of [
    ['200000', 200000],
    ['200,000', 200000],
    ['200.000', 200000],
    [' 1 200 000 ', 1200000],
    ['', null],
    ['1.5', undefined],
    ['20,00', undefined],
    ['1,200.000', undefined],
    ['-5', undefined],
    ['0', undefined],
    ['200k', undefined],
  ] as const)
    expect([typed, numberOf(typed)]).toEqual([typed, told])
  const onSayWindow = vi.fn().mockResolvedValue(undefined)
  const own: Role = role({ id: 'c', name: 'Coder', provider_id: 'p1', model_id: 'small' })
  const rows = [{ provider_id: 'p1', model_id: 'small', context_window: null, source: null, said_by_you: null }]
  show([own], { providers: [provider('p1', 'Local')], onWindows: vi.fn().mockResolvedValue(rows), onSayWindow })
  await open('Coder')
  const reads = answer('How much it reads')
  await userEvent.click(await reads.findByRole('button', { name: 'Not known, set how much small on Local reads' }))
  const field = reads.getByLabelText('At most this many tokens small reads')
  for (const wrong of ['1', '9,999,999,999']) {
    await userEvent.clear(field)
    await userEvent.type(field, `${wrong}{Enter}`)
    expect(field).toHaveAccessibleDescription(/No model reads that: type a number from 1,000 to 100,000,000/)
  }
  expect(onSayWindow).not.toHaveBeenCalled()
  await userEvent.clear(field)
  await userEvent.type(field, '200.000{Enter}')
  expect(onSayWindow).toHaveBeenCalledWith('p1', 'small', 200000)
  await act(async () => {})
})
