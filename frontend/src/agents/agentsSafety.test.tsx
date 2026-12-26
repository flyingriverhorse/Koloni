import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { KnowledgeItem, Role } from '../api/types'
import { TOOL_GROUPS } from './roleTools'
import { answer, cell, open, panel, role, show } from './testPage'

// The Agents page gives permissions: no role gains a tool the user did not turn on, and each tool a click moves is named.

const coder = role({ id: 'c', name: 'Coder', tools: ['read_file', 'read_backlog', 'write_file', 'edit_file'] })
const side = (name: string) =>
  within(panel('Coder')).getByRole('button', { name: new RegExp(`^${name}`), description: /./ })
const tile = (name: string) => within(panel('Coder')).getByRole('button', { name })
const undo = () => screen.findByRole('button', { name: 'Undo' })

test('a side names every tool its click moves, moves those and no other, and Undo puts the list back as it was', async () => {
  const { onPatch, kept, write } = show([coder])
  await open('Coder')
  // one it has in part never gives the rest by one click: it takes away what the role has of it
  expect(side('Read files')).toHaveAttribute('aria-pressed', 'mixed')
  expect(side('Read files')).toHaveAccessibleDescription('Turns off: Read files')
  await userEvent.click(side('Read files'))
  expect(onPatch).toHaveBeenLastCalledWith('c', { tools: ['read_backlog', 'write_file', 'edit_file'] })
  expect(await screen.findByText('Read files: off (Read files), saved.')).toBeInTheDocument()
  // one it has nothing of gives all of it
  const all = 'List folders, Read files, Search, Look at images'
  expect(side('Read files')).toHaveAccessibleDescription(`Turns on: ${all}`)
  await userEvent.click(side('Read files'))
  expect(await screen.findByText(`Read files: on (${all}), saved.`)).toBeInTheDocument()
  expect(kept.now[0].tools).toEqual([
    'read_backlog',
    'write_file',
    'edit_file',
    'list_dir',
    'read_file',
    'search',
    'view_image',
  ])
  await userEvent.click(await undo())
  await waitFor(() => expect(kept.now[0].tools).toEqual(['read_backlog', 'write_file', 'edit_file']))
  act(() => void write('c', { tools: coder.tools }))
  await waitFor(() => expect(kept.now[0].tools).toEqual(coder.tools))
  // a whole side is taken away, and that names its tools too
  expect(side('Change files')).toHaveAccessibleDescription('Turns off: Write files, Edit files')
  await userEvent.click(side('Change files'))
  await waitFor(() => expect(kept.now[0].tools).toEqual(['read_file', 'read_backlog']))
  expect(await screen.findByText('Change files: off (Write files, Edit files), saved.')).toBeInTheDocument()
})

test('a side never takes a role’s last tools away', async () => {
  const { onPatch } = show([{ ...coder, tools: ['write_file', 'edit_file'] }])
  await open('Coder')
  expect(side('Change files')).toHaveAttribute('aria-disabled', 'true')
  expect(side('Change files')).toHaveAccessibleDescription('A role needs at least one tool: turn another on first')
  await userEvent.click(side('Change files'))
  // the drawing's side is the same button
  await userEvent.click(panel('Coder').querySelector('.ag-big [data-side=write]')!)
  expect(onPatch).not.toHaveBeenCalled()
})

test('a side of two groups of tools says which are for your computer', async () => {
  const { onPatch, kept } = show([{ ...coder, tools: ['read_file', 'browser_click', 'browser_type'] }])
  await open('Coder')
  // has the browser's in part: a click gives none of the computer's
  expect(side('Use a screen')).toHaveAccessibleDescription('Turns off, in a browser: Click, Type')
  await userEvent.click(side('Use a screen'))
  expect(onPatch).toHaveBeenLastCalledWith('c', { tools: ['read_file'] })
  expect(await screen.findByText('Use a screen: off (in a browser: Click, Type), saved.')).toBeInTheDocument()
  expect(side('Use a screen')).toHaveAccessibleDescription(
    /^Turns on, in a browser: Open a page, .*, Console; on your computer: Open windows, .*, Open a program$/,
  )
  await userEvent.click(side('Use a screen'))
  await waitFor(() => expect(kept.now[0].tools).toContain('computer_open'))
})

test('a side gives no tool of a group that is not shown here, and leaves one the role has', async () => {
  const has: Role = { ...coder, tools: ['read_file', 'computer_press'] }
  const { onPatch } = show([has], { groups: TOOL_GROUPS.filter(group => group !== 'Computer') })
  await open('Coder')
  await userEvent.click(side('Use a screen'))
  const sent = onPatch.mock.calls[0][1].tools!
  expect(sent.filter(name => name.startsWith('computer_'))).toEqual(['computer_press'])
  expect(sent.some(name => name.startsWith('browser_'))).toBe(true)
})

test('a tool switched off on the Tools page is said to be on its side and in the cell’s name, and stays off', async () => {
  show([coder], { off: ['write_file', 'edit_file'] })
  expect(cell('Coder')).not.toHaveAccessibleName(/change files/)
  await open('Coder')
  expect(side('Change files')).toHaveTextContent('yes, but off on the Tools page')
})

test('opening, looking at every tab, folding, finding and drawing again change nothing', async () => {
  const { onPatch, onReset, onCreate, write } = show([coder, role({})])
  const read = await open('Coder')
  for (const tab of within(read).getAllByRole('tab')) await userEvent.click(tab)
  await userEvent.type(screen.getByRole('searchbox', { name: 'Find a role' }), 'rev{Escape}')
  await userEvent.click(screen.getByRole('button', { name: /^run commands/ }))
  act(() => void write('c', { description: 'Said by another' }))
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  expect(onPatch).not.toHaveBeenCalled()
  expect(onReset).not.toHaveBeenCalled()
  expect(onCreate).not.toHaveBeenCalled()
})

test('Undo puts back only what its change moved, and is gone once the role was changed since', async () => {
  const { onPatch, write } = show([coder])
  await open('Coder')
  await userEvent.click(side('Run commands'))
  await undo()
  // someone else (an agent, another window) took a tool away meanwhile: an Undo would give it back
  act(() => void write('c', { tools: ['read_file'] }))
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  // a change of the model part is taken back with that field alone
  await userEvent.click(answer('Runs as').getByRole('checkbox'))
  await userEvent.click(await undo())
  expect(onPatch).toHaveBeenLastCalledWith('c', { inside_cli: false })
  expect(await screen.findByText('Taken back.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
})

test('two clicks before the first is saved both count, one after another; one Undo takes back the last', async () => {
  const waiting: (() => void)[] = []
  const shown = show([coder])
  shown.onPatch.mockImplementation(
    (id, change) => new Promise(done => waiting.push(() => done(shown.write(id, change)))),
  )
  await open('Coder', 'Tools')
  await userEvent.click(tile('Run commands'))
  await userEvent.click(tile('Search'))
  // the second waits for the first, and is built on it
  expect(shown.onPatch).toHaveBeenCalledTimes(1)
  await act(async () => waiting.shift()!())
  expect(shown.onPatch).toHaveBeenLastCalledWith('c', { tools: [...coder.tools, 'run_command', 'search'] })
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  await act(async () => waiting.shift()!())
  await userEvent.click(await undo())
  expect(shown.onPatch).toHaveBeenLastCalledWith('c', { tools: [...coder.tools, 'run_command'] })
})

/** The page over the Coder, its saves answered one by one. */
function held(props: Parameters<typeof show>[1] = {}, asBuilt: Partial<Role> = {}) {
  const waiting: (() => void)[] = []
  const shown = show([coder], props, asBuilt)
  const later = <T,>(work: () => T) => new Promise<T>(done => waiting.push(() => done(work())))
  shown.onPatch.mockImplementation((id, change) => later(() => shown.write(id, change)))
  shown.onReset.mockImplementation(id => later(() => shown.write(id, asBuilt)))
  return { ...shown, later, land: () => act(async () => waiting.shift()!()) }
}

test('a tool clicked before an Undo is saved does not bring back what the Undo takes away', async () => {
  const { land, kept, onPatch } = held()
  await open('Coder', 'Tools')
  await userEvent.click(tile('Run commands'))
  await land()
  await userEvent.click(await undo())
  await userEvent.click(tile('Search'))
  await land()
  expect(kept.now[0].tools).toEqual(coder.tools)
  await land()
  expect(onPatch).toHaveBeenCalledTimes(3)
  expect(kept.now[0].tools).toEqual([...coder.tools, 'search'])
  expect(tile('Run commands')).toHaveAttribute('aria-pressed', 'false')
  // and that one's Undo moves that one alone
  await userEvent.click(await undo())
  await land()
  expect(kept.now[0].tools).toEqual(coder.tools)
})

test('a side clicked before a reset is saved moves its own tools on what the reset left', async () => {
  const { land, kept } = held({}, { tools: ['read_file', 'lookup'] })
  await open('Coder')
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  await userEvent.click(side('Run commands'))
  await land()
  await land()
  expect(kept.now[0].tools).toEqual(['read_file', 'lookup', 'run_command'])
  await userEvent.click(await undo())
  await land()
  expect(kept.now[0].tools).toEqual(['read_file', 'lookup'])
})

test('a tile clicked before a knowledge is saved leaves the tools that knowledge brought', async () => {
  const page: { now?: ReturnType<typeof held> } = {}
  const give = givesTools(() => page.now!)
  const useKnowledge = vi.fn((...one: Parameters<typeof give>) => page.now!.later(() => one).then(() => give(...one)))
  page.now = held({
    projectId: 'p1',
    knowledge: [item as unknown as KnowledgeItem],
    knowledgeActions: { useKnowledge },
  })
  await open('Coder', 'Knowledge')
  await userEvent.click(screen.getByRole('switch', { name: 'Knowledge Pay' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Tools' }))
  await userEvent.click(tile('Search'))
  await page.now.land()
  await page.now.land()
  expect(page.now.kept.now[0].tools).toEqual([...coder.tools, 'lookup', 'learn', 'search'])
})

test('one refused: nothing built on it is sent, and the role is drawn as it is saved', async () => {
  let refuse = () => {}
  const onPatch = vi.fn(
    () => new Promise<Role>((_, no) => (refuse = () => no({ detail: 'unknown tool: run_command' }))),
  )
  show([coder], { onPatch })
  await open('Coder', 'Tools')
  await userEvent.click(tile('Run commands'))
  await userEvent.click(tile('Search'))
  await act(async () => refuse())
  expect(await screen.findByRole('alert')).toHaveTextContent('unknown tool: run_command')
  expect(tile('Run commands')).toHaveAttribute('aria-pressed', 'false')
  expect(tile('Search')).toHaveAttribute('aria-pressed', 'false')
  expect(onPatch).toHaveBeenCalledTimes(1)
})

const categories = [
  { key: 'build', name: 'Build', colour: 'amber' as const },
  { key: 'check', name: 'Check', colour: 'green' as const },
]

test('a role moved to another category, or switched, is sent that alone', async () => {
  const { onPatch } = show([coder], { categories })
  await open('Coder')
  await userEvent.selectOptions(screen.getByLabelText("Coder's category"), 'check')
  expect(onPatch).toHaveBeenLastCalledWith('c', { kind: 'check' })
  await userEvent.click(within(panel('Coder')).getByRole('switch', { name: 'Coder on' }))
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('c', { enabled: false }))
})

test('a reset says each tool it turned on or off, and Undo puts back what it moved', async () => {
  const { onPatch, kept } = show([coder], {}, { tools: ['read_file', 'run_command'], max_tokens: null })
  await open('Coder')
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  expect(
    await screen.findByText(
      'Back to its default, saved. Tools turned on: Run commands. Tools turned off: Read the To-do list, Write files, Edit files.',
    ),
  ).toBeInTheDocument()
  await userEvent.click(await undo())
  expect(onPatch).toHaveBeenLastCalledWith('c', { tools: coder.tools })
  await waitFor(() => expect(kept.now[0].tools).toEqual(coder.tools))
})

const item = { id: 'k1', project_id: 'p1', knowledge: { topic: 'Pay' }, used_by: [], state: { learned: null } }
/** The server ticks the tools a knowledge needs with it. */
const givesTools = (now: () => ReturnType<typeof show>) =>
  vi.fn(async (_id: string, roleId: string, mode: 'full' | 'map' | null) => {
    const { kept, write } = now()
    const one = kept.now.find(role => role.id === roleId)!
    return write(roleId, {
      knows: mode ? [{ knowledge_id: 'k1', mode, topic: 'Pay', project_id: 'p1' }] : [],
      tools: mode ? [...new Set([...one.tools, 'lookup', 'learn'])] : one.tools,
    })
  })

test('a knowledge that brings tools names them, and Undo takes both away', async () => {
  const page: { now?: ReturnType<typeof show> } = {}
  const useKnowledge = givesTools(() => page.now!)
  page.now = show([coder], {
    projectId: 'p1',
    knowledge: [item as unknown as KnowledgeItem],
    knowledgeActions: { useKnowledge },
  })
  await open('Coder', 'Knowledge')
  await userEvent.click(screen.getByRole('switch', { name: 'Knowledge Pay' }))
  expect(await screen.findByText(/^Pay: Map, saved\. Tools turned on: .*, /)).toBeInTheDocument()
  await userEvent.click(await undo())
  await waitFor(() => expect(page.now!.kept.now[0]).toMatchObject({ knows: [], tools: coder.tools }))
})

test('a knowledge taken away and given back by Undo brings no tool the role did not have', async () => {
  const page: { now?: ReturnType<typeof show> } = {}
  const useKnowledge = givesTools(() => page.now!)
  const knows: Role['knows'] = [{ knowledge_id: 'k1', mode: 'map', topic: 'Pay', project_id: 'p1' }]
  // (Its lookup and learn were turned off by the user since.)
  page.now = show([{ ...coder, knows }], {
    projectId: 'p1',
    knowledge: [item as unknown as KnowledgeItem],
    knowledgeActions: { useKnowledge },
  })
  await open('Coder', 'Knowledge')
  await userEvent.click(screen.getByRole('switch', { name: 'Knowledge Pay' }))
  await waitFor(() => expect(page.now!.kept.now[0].knows).toEqual([]))
  await userEvent.click(await undo())
  expect(await screen.findByText('Taken back.')).toBeInTheDocument()
  expect(page.now.kept.now[0]).toMatchObject({ knows, tools: coder.tools })
})

test('a copy has the tools of the role it copies and no other, whatever a knowledge brings', async () => {
  const page: { now?: ReturnType<typeof show> } = {}
  const useKnowledge = givesTools(() => page.now!)
  const knows: Role['knows'] = [{ knowledge_id: 'k1', mode: 'map', topic: 'Pay', project_id: 'p1' }]
  page.now = show([{ ...coder, knows, mcp: ['github'], skills: ['tidy'] }], {
    projectId: 'p1',
    knowledge: [item as unknown as KnowledgeItem],
    knowledgeActions: { useKnowledge },
  })
  await open('Coder')
  await userEvent.click(screen.getByRole('button', { name: 'Make a copy' }))
  expect(screen.getByLabelText('Copy of')).toHaveDisplayValue('Coder')
  await userEvent.click(screen.getByRole('button', { name: 'Create role' }))
  await waitFor(() => expect(screen.getByRole('complementary', { name: 'Role Coder copy' })).toBeInTheDocument())
  const made = page.now.kept.now.find(one => one.id === 'new')!
  expect(made).toMatchObject({ name: 'Coder copy', tools: coder.tools, mcp: ['github'], skills: ['tidy'], knows })
})
