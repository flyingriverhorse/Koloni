import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { RoleModel } from '../api/types'
import { levelsKnown, namedLevel } from '../models/levels'
import { answer, cell, open, panel, provider, role, show } from './testPage'

// A role read at the right: each change is saved at once and can be taken back; only its words have a Save.

const documenter = role({
  id: 'r2',
  name: 'Documenter',
  description: 'Writes the docs',
  instructions: 'Short.',
  tools: ['read_file', 'write_file'],
  builtin: false,
})
const seg = (name: string) => screen.getByRole('radio', { name })
/** What each role would run on, as the server answers it. */
const runs = (...rows: Partial<RoleModel>[]) => vi.fn().mockResolvedValue(rows as RoleModel[])

test('its words have Save and Cancel; saved, they can be taken back; a built-in role keeps its name', async () => {
  const { onPatch } = show([role({}), documenter])
  await open('Reviewer', 'Instructions')
  expect(screen.getByLabelText('Name')).toHaveAttribute('readonly')
  const words = screen.getByRole('textbox', { name: 'Instructions' })
  expect(words).toHaveAccessibleDescription(
    'Say what this role must do that a good model would not do by itself: how it tries what it reports, what to hand back, what it must not touch, how it knows it is done. Two or three sentences are enough. Leave out today’s files: each task names them. For example: Before a release, compare CHANGELOG.md with the commits since the last tag. List what is missing. Change no file.',
  )
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  await userEvent.type(words, ' Read first.')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(words).toHaveValue('Be strict.')
  await userEvent.type(words, ' Read first.')
  // typed and not saved, it is there after a look at another tab - and Esc loses nothing
  await userEvent.keyboard('{Escape}')
  await userEvent.click(screen.getByRole('tab', { name: 'Tools' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Instructions' }))
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue('Be strict. Read first.')
  expect(onPatch).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // only what was typed is sent
  expect(onPatch).toHaveBeenLastCalledWith('r1', { instructions: 'Be strict. Read first.' })
  expect(await screen.findByText('Its words, saved.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  expect(onPatch).toHaveBeenLastCalledWith('r1', { instructions: 'Be strict.' })
  expect(await screen.findByText('Taken back.')).toBeInTheDocument()
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue('Be strict.')
  // a role of your own: its name too, but never none
  await userEvent.click(cell('Documenter'))
  const name = screen.getByLabelText('Name')
  expect(name).not.toHaveAttribute('readonly')
  await userEvent.clear(name)
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
})

test('words typed and not saved wait for their role while the page is open', async () => {
  const { onPatch } = show([role({}), documenter])
  await open('Reviewer', 'Instructions')
  await userEvent.type(screen.getByRole('textbox', { name: 'Instructions' }), ' Read first.')
  await userEvent.click(cell('Documenter'))
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue('Short.')
  await userEvent.click(cell('Reviewer'))
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue('Be strict. Read first.')
  expect(onPatch).not.toHaveBeenCalled()
})

test('Esc in a field that is kept as it is left puts the old text back and saves nothing', async () => {
  const { onPatch } = show([{ ...documenter, max_tokens: 9000 }])
  const read = await open('Documenter')
  const most = answer('Safety stop').getByLabelText('At most this many tokens')
  await userEvent.type(most, '99{Escape}')
  expect(most).toHaveValue('9000')
  expect(most).toHaveFocus()
  await userEvent.tab()
  expect(onPatch).not.toHaveBeenCalled()
  // nothing typed: Esc is the panel's again
  most.focus()
  await userEvent.keyboard('{Escape}')
  expect(read).not.toContainElement(document.activeElement as HTMLElement)
})

test('left empty, what it is told instead is said, true for the Orchestrator too', async () => {
  const lead = role({ id: 'l', name: 'Lead', instructions: '' })
  show([lead, { ...documenter, instructions: '' }])
  await userEvent.click(screen.getByRole('tab', { name: 'Instructions' }))
  expect(screen.getByLabelText('Name')).toHaveValue('Orchestrator')
  expect(screen.getByRole('note')).toHaveTextContent(
    'No instructions: the one you talk to is told none. One that another agent opens is told What it does.',
  )
  await userEvent.click(cell('Documenter'))
  expect(screen.getByRole('note')).toHaveTextContent('No instructions: it is told What it does.')
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveAccessibleDescription(/it is told What it does\./)
  await userEvent.type(screen.getByRole('textbox', { name: 'Instructions' }), 'Short.')
  expect(screen.queryByRole('note')).toBeNull()
})

test('words the server refuses stay typed, with why', async () => {
  show([documenter], { onPatch: vi.fn().mockRejectedValue({ detail: 'a role is called that' }) })
  await open('Documenter', 'Instructions')
  await userEvent.type(screen.getByLabelText('Name'), ' two')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('a role is called that')
  expect(screen.getByLabelText('Name')).toHaveValue('Documenter two')
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
})

test('KOLONİ’s own role goes back to its default, a role of yours is deleted on a yes', async () => {
  const { onReset, onDelete } = show([role({}), documenter])
  await open('Reviewer')
  expect(screen.queryByRole('button', { name: 'Delete role' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
  expect(onReset).toHaveBeenCalledWith('r1')
  await open('Documenter')
  expect(screen.queryByRole('button', { name: 'Reset to default' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Delete role' }))
  expect(onDelete).not.toHaveBeenCalled()
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Delete role' }))
  expect(onDelete).toHaveBeenCalledWith('r2')
  await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Role Documenter' })).toBeNull())
})

/** The thinking answer (K-ladder): Auto or one fixed level, then one ladder of the levels, Off to Max, as radios. */
const mode = (name: 'Auto' | 'One fixed level') =>
  within(screen.getByRole('radiogroup', { name: 'Thinking' })).getByRole('radio', { name })
const ladder = () => screen.getByRole('radiogroup', { name: /^(Fixed level|Most the Orchestrator may pick)$/ })
const rung = (name: string) => within(ladder()).getByRole('radio', { name })
const checked = () =>
  within(ladder())
    .queryAllByRole('radio', { checked: true })
    .map(radio => radio.closest('label')?.textContent)
const thinks = () => answer('How hard it thinks')

test('K-ladder: in Auto the ladder picks the most; one fixed level is any level its model takes, each kept at once', async () => {
  const { onPatch, kept } = show([role({}), documenter], {
    onRoleModels: runs(
      { role: 'Reviewer', efforts: ['off', 'low', 'medium', 'high', 'xhigh'] },
      { role: 'Documenter', efforts: [] },
    ),
  })
  await open('Reviewer')
  expect(await screen.findByText(/Its model takes: Off, Low, Medium, High, XHigh\./)).toBeInTheDocument()
  // Auto by default: up to High; it never picks Off; Max is struck, and the note says why.
  expect(thinks().now).toBe('Auto · up to High')
  expect(mode('Auto')).toBeChecked()
  expect(ladder()).toHaveAccessibleName('Most the Orchestrator may pick')
  expect(ladder()).toHaveAccessibleDescription(
    'Auto picks a level for each task, from Low up to High. Click a level to move “most”.',
  )
  expect(checked()).toEqual(['Highmost'])
  expect(rung('Off')).toBeDisabled()
  expect(rung('Max')).toBeDisabled()
  expect(screen.getByText(/Max: not taken by this model\./)).toBeInTheDocument()
  await userEvent.click(rung('Medium'))
  expect(checked()).toEqual(['Mediummost'])
  expect(onPatch).toHaveBeenLastCalledWith('r1', { max_effort: 'medium' })
  expect(await screen.findByText('How hard it thinks, saved.')).toBeInTheDocument()
  // One fixed level: Medium; a click picks another - one checked
  await userEvent.click(mode('One fixed level'))
  expect(ladder()).toHaveAccessibleName('Fixed level')
  expect(checked()).toEqual(['Medium'])
  expect(ladder()).toHaveAccessibleDescription(
    'Every task gets Medium. The Orchestrator doesn’t change it. Click another level to change it.',
  )
  await userEvent.click(rung('Off'))
  await userEvent.click(rung('XHigh'))
  expect(checked()).toEqual(['XHigh'])
  await waitFor(() => expect(kept.now[0]).toMatchObject({ effort: 'xhigh', max_effort: null }))
  expect(thinks().now).toBe('Always XHigh')
  // a model that takes none: nothing to choose, and nothing is sent
  await open('Documenter')
  expect(screen.getByText(/The model’s levels are not known: nothing is sent\./)).toBeInTheDocument()
  expect(thinks().now).toBe('The model’s own')
  expect(rung('Low')).toBeDisabled()
  expect(mode('Auto')).toBeEnabled()
  expect(mode('One fixed level')).toBeDisabled()
})

test('K-ladder: a most set earlier above a fixed level is said under the ladder, and Remove takes it away', async () => {
  const { onPatch } = show([role({ effort: 'low', max_effort: 'medium' })], {
    onRoleModels: runs({ role: 'Reviewer', efforts: ['off', 'low', 'medium', 'high'] }),
  })
  await open('Reviewer')
  await screen.findByText(/Its model takes: Off, Low, Medium, High\./)
  expect(thinks().now).toBe('Low, up to Medium')
  expect(checked()).toEqual(['Low'])
  expect(screen.getByText(/The Orchestrator may also go up to Medium \(set earlier\)\./)).toBeInTheDocument()
  // another level leaves it as it was
  await userEvent.click(rung('Off'))
  expect(onPatch).toHaveBeenLastCalledWith('r1', { effort: 'off', max_effort: 'medium' })
  await userEvent.click(screen.getByRole('button', { name: 'Remove the most of Medium' }))
  expect(screen.queryByText(/may also go up to/)).toBeNull()
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r1', { max_effort: null }))
})

test('nothing is said of the levels before they are known, and where they could not be looked up, that is said', async () => {
  let answered: (rows: RoleModel[]) => void = () => {}
  const { unmount } = show([role({})], { onRoleModels: () => new Promise(done => (answered = done)) })
  await open('Reviewer')
  expect(screen.getByText(/Looking up the model’s levels…/)).toBeInTheDocument()
  answered([{ role: 'Reviewer', efforts: ['low'] } as RoleModel])
  expect(await screen.findByText(/Its model takes: Low\./)).toBeInTheDocument()
  unmount()
  show([role({})], { onRoleModels: vi.fn().mockRejectedValue(new Error('down')) })
  await open('Reviewer')
  expect(await screen.findByText(/Could not look up the model’s levels\./)).toBeInTheDocument()
  expect(rung('High')).toBeDisabled()
})

test('a saved level the model does not take is shown struck, and can be taken back to Auto', async () => {
  const { onPatch } = show([role({ effort: 'max', max_effort: 'max' })], {
    onRoleModels: runs({ role: 'Reviewer', efforts: ['low', 'medium'] }),
  })
  await open('Reviewer')
  await screen.findByText(/Its model takes: Low, Medium\./)
  expect(mode('One fixed level')).toBeChecked()
  expect(checked()).toEqual(['Max'])
  expect(rung('Max')).toBeDisabled()
  expect(
    screen.getByText(
      /Off, High, XHigh, Max: not taken by this model\. Max as saved: the nearest lower level it takes is sent, or none\./,
    ),
  ).toBeInTheDocument()
  // back to Auto, a most its model does not take goes too
  await userEvent.click(mode('Auto'))
  expect(onPatch).toHaveBeenLastCalledWith('r1', { effort: null, max_effort: null })
})

test('K-ladder: Auto’s most is shown at the nearest lower level its model takes, and a most of Off is said and removed', async () => {
  const { onPatch, unmount } = show([role({})], {
    onRoleModels: runs({ role: 'Reviewer', efforts: ['low', 'medium'] }),
  })
  await open('Reviewer')
  await screen.findByText(/Its model takes: Low, Medium\./)
  expect(checked()).toEqual(['Mediummost'])
  expect(
    screen.getByText('Auto picks a level for each task, from Low up to Medium. Click a level to move “most”.'),
  ).toBeInTheDocument()
  // shown only: nothing is saved by looking
  expect(onPatch).not.toHaveBeenCalled()
  unmount()
  const off = show([role({ max_effort: 'off' })], {
    onRoleModels: runs({ role: 'Reviewer', efforts: ['off', 'low', 'high'] }),
  })
  await open('Reviewer')
  await screen.findByText(/Its model takes: Off, Low, High\./)
  expect(checked()).toEqual(['Lowmost'])
  expect(rung('Off')).toBeDisabled()
  expect(screen.getByText(/Up to Off \(set earlier\)\./)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Remove the most of Off' }))
  expect(checked()).toEqual(['Highmost'])
  expect(off.onPatch).toHaveBeenLastCalledWith('r1', { max_effort: null })
})

test('K-ladder: back to Auto keeps a most set earlier while the levels are not known, and takes away a most of Off', async () => {
  const { onPatch, unmount } = show([role({ effort: 'high', max_effort: 'xhigh' })], {
    onRoleModels: runs({ role: 'Reviewer', efforts: [] }),
  })
  await open('Reviewer')
  await screen.findByText(/The model’s levels are not known/)
  await userEvent.click(mode('Auto'))
  expect(onPatch).toHaveBeenLastCalledWith('r1', { effort: null, max_effort: 'xhigh' })
  unmount()
  const off = show([role({ effort: 'off', max_effort: 'off' })], {
    onRoleModels: runs({ role: 'Reviewer', efforts: ['off', 'low', 'high'] }),
  })
  await open('Reviewer')
  await screen.findByText(/Its model takes: Off, Low, High\./)
  await userEvent.click(mode('Auto'))
  expect(off.onPatch).toHaveBeenLastCalledWith('r1', { effort: null, max_effort: null })
  expect(checked()).toEqual(['Highmost'])
})

test('which model a role uses is one choice, and each choice clears what the others left', async () => {
  const { onPatch } = show([role({}), role({ id: 'r3', name: 'Debugger', tier: 'strongest', tier_min: 'balanced' })], {
    providers: [provider('p1', 'Local'), provider('p2', 'Claude Code')],
  })
  await open('Reviewer')
  const uses = screen.getByRole('radiogroup', { name: 'Who picks it?' })
  expect(seg('Orchestrator')).toBeChecked()
  expect(
    within(uses)
      .getAllByRole('radio')
      .map(o => o.closest('label')?.textContent),
  ).toEqual(['Orchestrator', 'As the chat', 'One tier', 'One model'])
  expect(uses).toHaveAccessibleDescription(
    'It picks the model for each job, and says why. Where it names none: the first of a tier in this range.',
  )
  expect(screen.queryByRole('radiogroup', { name: 'Tier' })).toBeNull()
  expect(screen.queryByLabelText('Provider')).toBeNull()
  expect(screen.getByLabelText('From')).toHaveValue('fast')
  expect(screen.getByLabelText('To')).toHaveValue('strongest')
  // an end left where it is, is no bound: sent as null
  await userEvent.selectOptions(screen.getByLabelText('From'), 'balanced')
  expect(onPatch).toHaveBeenLastCalledWith('r1', { tier_min: 'balanced', tier_max: null })
  // ends never cross: the other one goes with it
  await userEvent.selectOptions(screen.getByLabelText('To'), 'fast')
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r1', { tier_min: null, tier_max: 'fast' }))

  await open('Debugger')
  expect(answer('Which model').now).toBe('Always strongest')
  expect(seg('One tier')).toBeChecked()
  expect(screen.getByText('Always this tier. The Orchestrator can’t change it.')).toBeInTheDocument()
  expect(screen.queryByLabelText('From')).toBeNull()
  await userEvent.click(seg('Fast'))
  const none = { provider_id: null, model_id: null, tier: null, tier_min: null, tier_max: null }
  expect(onPatch).toHaveBeenLastCalledWith('r3', { ...none, tier: 'fast' })
  await userEvent.click(seg('One model'))
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r3', { ...none, provider_id: 'p1' }))
  expect(screen.getByText('This model, whatever the job, unless you name another in the chat.')).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Provider'), 'p2')
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r3', { provider_id: 'p2', model_id: null }))
  // a name typed is kept as the field is left, not at each letter
  const calls = onPatch.mock.calls.length
  await userEvent.type(screen.getByLabelText('Model name'), 'opus')
  expect(onPatch).toHaveBeenCalledTimes(calls)
  await userEvent.tab()
  expect(onPatch).toHaveBeenLastCalledWith('r3', { model_id: 'opus' })
  await waitFor(() => expect(answer('Which model').now).toBe('Claude Code · opus'))
  await userEvent.click(seg('As the chat'))
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r3', { ...none, tier: 'conversation' }))
  expect(screen.getByText('Whatever the chat’s model picker says.')).toBeInTheDocument()
})

test('with no provider there is no one model to choose', async () => {
  show([role({})])
  await open('Reviewer')
  expect(seg('One model')).toBeDisabled()
})

test('K-rol-model-sirasi: the models tried first are added, reordered and removed, each kept in that order', async () => {
  const { onPatch } = show([role({ models: [{ provider_id: 'p1', model_id: 'big' }] })], {
    providers: [
      provider('p1', 'Local'),
      provider('p2', 'Claude Code'),
      provider('p3', 'Paid Api', { for_agents: false }),
    ],
  })
  await open('Reviewer')
  expect(answer('Which model').now).toBe('First big, then Orchestrator · fast–strongest')
  // the list is its own field: the one choice above it stays as it was
  expect(seg('Orchestrator')).toBeChecked()
  expect(screen.getByText('Up to 5 from the team guide, tried in order before the choice above.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '+ Add a model' }))
  // Cancel folds the row away; the button is back
  await userEvent.click(screen.getByRole('button', { name: 'Cancel adding a model' }))
  expect(screen.queryByLabelText('Preferred model name')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: '+ Add a model' }))
  // only providers in the team guide can be added
  expect(
    within(screen.getByLabelText('Preferred models'))
      .getAllByRole('option')
      .map(o => o.textContent),
  ).toEqual(['Local', 'Claude Code'])
  // one that is there is not added twice
  await userEvent.type(screen.getByLabelText('Preferred model name'), 'big')
  expect(screen.getByRole('button', { name: 'Add' })).toBeDisabled()
  await userEvent.selectOptions(screen.getByLabelText('Preferred models'), 'p2')
  await userEvent.type(screen.getByLabelText('Preferred model name'), 'opus')
  await userEvent.click(screen.getByRole('button', { name: 'Add' }))
  const order = () =>
    within(screen.getByRole('list', { name: 'Preferred models, in order' }))
      .getAllByRole('listitem')
      .map(li => li.textContent?.split(' ↑')[0])
  expect(order()).toEqual(['1. Local · big', '2. Claude Code · opus'])
  expect(screen.getByLabelText('Preferred model name')).toHaveValue('')
  await userEvent.click(screen.getByRole('button', { name: 'Move opus up' }))
  expect(order()).toEqual(['1. Claude Code · opus', '2. Local · big'])
  await userEvent.click(screen.getByRole('button', { name: 'Remove big' }))
  await waitFor(() =>
    expect(onPatch).toHaveBeenLastCalledWith('r1', { models: [{ provider_id: 'p2', model_id: 'opus' }] }),
  )
})

test('who may move it: all in the team guide, none, or only the guide’s providers that are ticked', async () => {
  const { onPatch } = show([role({})], {
    providers: [provider('p1', 'Local'), provider('p2', 'Fast'), provider('p3', 'Paid Api', { for_agents: false })],
  })
  await open('Reviewer')
  expect(answer('Who may move it').now).toBe('Any in the team guide')
  expect(seg('Any provider in the team guide')).toBeChecked()
  expect(screen.queryByRole('checkbox', { name: 'Fast' })).toBeNull()
  await userEvent.click(screen.getByRole('radio', { name: /^No one/ }))
  expect(onPatch).toHaveBeenLastCalledWith('r1', { pick_from: [] })
  expect(answer('Who may move it').now).toBe('No one')
  await userEvent.click(seg('Only these'))
  // only what is in the team guide can be ticked
  expect(screen.queryByLabelText('Paid Api')).toBeNull()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Fast' }))
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r1', { pick_from: ['p2'] }))
  await userEvent.click(seg('Any provider in the team guide'))
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r1', { pick_from: null }))
})

test('a role’s list is shown as it is kept: a provider no longer in the guide stays ticked, and says so', async () => {
  show([role({ pick_from: ['p3'] })], {
    providers: [provider('p1', 'Local'), provider('p3', 'Paid Api', { for_agents: false })],
  })
  await open('Reviewer')
  expect(seg('Only these')).toBeChecked()
  expect(screen.getByLabelText(/Paid Api/)).toBeChecked()
  expect(screen.getByText(/not in the team guide now/)).toBeInTheDocument()
  expect(screen.getByLabelText('Local')).not.toBeChecked()
})

test('a role’s limit on tokens is a whole number above zero, or none - and says whom it does not hold', async () => {
  const { onPatch } = show([role({ max_tokens: 8000 })])
  await open('Reviewer')
  const stop = answer('Safety stop')
  expect(stop.now).toBe('At 8,000 tokens')
  expect(stop.getByText('Stops one runaway agent of this role. Empty: no limit.')).toBeInTheDocument()
  expect(stop.getByText(/an agent carried on for a later\s+message starts again from zero/)).toBeInTheDocument()
  expect(stop.getByText(/A model that reports nothing is not held by this/)).toBeInTheDocument()
  const tokens = stop.getByLabelText('At most this many tokens')
  expect(tokens).toHaveValue('8000')
  await userEvent.clear(tokens)
  await userEvent.type(tokens, '0{Enter}')
  expect(tokens).toHaveAttribute('aria-invalid', 'true')
  expect(onPatch).not.toHaveBeenCalled()
  await userEvent.clear(tokens)
  await userEvent.type(tokens, '50000{Enter}')
  expect(onPatch).toHaveBeenLastCalledWith('r1', { max_tokens: 50000 })
  await waitFor(() => expect(answer('Safety stop').now).toBe('At 50,000 tokens'))
  await userEvent.clear(tokens)
  await userEvent.tab()
  expect(onPatch).toHaveBeenLastCalledWith('r1', { max_tokens: null })
  await waitFor(() => expect(answer('Safety stop').now).toBe('No limit'))
})

test('89g: a role may also run inside the CLI that opens it - off until ticked, and it says what that costs', async () => {
  const { onPatch } = show([role({ builtin: false })])
  await open('Reviewer')
  const as = answer('Runs as')
  expect(as.now).toBe('Its own agent')
  const inside = as.getByRole('checkbox', { name: /Run inside the CLI/ })
  expect(inside).not.toBeChecked()
  // It depends on the agent that opens it running in Claude Code or Copilot, not on the role's own provider.
  expect(
    as.getByText('Only when the agent opening it runs in Claude Code or GitHub Copilot CLI, Native.'),
  ).toBeInTheDocument()
  expect(as.getByText(/the instructions hold any of % & \| < > !/)).toHaveTextContent(
    'Not offered when Claude Code is installed as an npm .cmd',
  )
  // ...and what of the role does not go with it there
  expect(
    as.getByText('works without its skills, MCP servers, knowledge, thinking level and KOLONİ’s own tools'),
  ).toBeInTheDocument()
  expect(as.getByText(/in GitHub Copilot CLI always/)).toBeInTheDocument()
  await userEvent.click(inside)
  expect(onPatch).toHaveBeenLastCalledWith('r1', { inside_cli: true })
})

test('the Orchestrator, whom nobody opens: no most, nobody moves it, and its levels are its own', async () => {
  const { onPatch } = show([role({ id: 'lead', name: 'Lead', kind: 'plan' })], {
    providers: [provider('p1', 'Local')],
    onRoleModels: runs({ role: 'Lead', efforts: ['low', 'medium', 'high'] }),
  })
  expect(panel('Orchestrator')).toBeInTheDocument()
  await screen.findByText(/Its model takes: Low, Medium, High\./)
  expect(thinks().now).toBe('Auto')
  expect(checked()).toEqual([])
  expect(screen.getByText('Auto: no level is sent; the chat’s level, or the model’s own, applies.')).toBeInTheDocument()
  expect(screen.queryByText(/It picks Low for reading/)).toBeNull()
  expect(
    within(screen.getByRole('radiogroup', { name: 'Who picks it?' }))
      .getAllByRole('radio')
      .map(o => o.closest('label')?.textContent),
  ).toEqual(['As the chat', 'One tier', 'One model'])
  expect(seg('As the chat')).toBeChecked()
  expect(screen.queryByText('Who may move it')).toBeNull()
  expect(screen.queryByText('Runs as')).toBeNull()
  // a higher level is its level, not a most
  await userEvent.click(rung('High'))
  expect(checked()).toEqual(['High'])
  expect(onPatch).toHaveBeenLastCalledWith('lead', { effort: 'high', max_effort: null })
  expect(screen.getByText('It runs at High, unless the chat’s model picker sets a level.')).toBeInTheDocument()
})

test('a model whose name sets its level, or that Copilot picks, says so where its levels are told (B-404)', async () => {
  const facts = { efforts: [], sources: { efforts: 'its name says its level' } } as never
  expect(levelsKnown([], namedLevel(facts))).toBe('Its name sets its level: nothing is sent.')
  expect(levelsKnown([], namedLevel({ efforts: [], sources: {} } as never))).toBe(
    'The model’s levels are not known: nothing is sent.',
  )
  const auto = { efforts: [], sources: { efforts: 'Copilot picks it (auto)' } } as never
  expect(levelsKnown([], namedLevel(auto))).toBe('Copilot picks the model and its level: nothing is sent.')
  const { unmount } = show([documenter], {
    onRoleModels: runs({ role: 'Documenter', efforts: [], level_named: true }),
  })
  await open('Documenter')
  expect(await screen.findByText(/Its name sets its level: nothing is sent\./)).toBeInTheDocument()
  expect(thinks().now).toBe('The model’s own')
  unmount()
  show([documenter], {
    onRoleModels: runs({
      role: 'Documenter',
      provider_name: 'Copilot',
      model_id: 'auto',
      efforts: [],
      level_named: true,
    }),
  })
  await open('Documenter')
  expect(await screen.findByText(/Copilot picks the model and its level: nothing is sent\./)).toBeInTheDocument()
})

const row = (over: Partial<RoleModel>): Partial<RoleModel> => ({
  role: 'Reviewer',
  provider_name: 'Claude Code',
  model_id: 'haiku',
  tier: 'balanced',
  source: 'tier',
  moved: null,
  cannot_run: null,
  efforts: ['low', 'high'],
  ...over,
})

test('a role says where it runs now and why, as its agent’s card says it (B-314)', async () => {
  const { unmount } = show([role({})], { onRoleModels: runs(row({})) })
  await open('Reviewer')
  expect(await screen.findByText(/^Runs on/)).toHaveTextContent(
    'Runs on Claude Code · haiku, thinking Auto · up to High — the first balanced model of your team guide, where the Orchestrator names no model.',
  )
  unmount()
  const moved = 'Copilot cannot be chosen now: the conversation’s model'
  const chat = show([role({})], { onRoleModels: runs(row({ source: 'conversation', moved })) })
  await open('Reviewer')
  expect(await screen.findByText(/^Runs on/)).toHaveTextContent(
    `Runs on the conversation’s model, thinking Auto · up to High — ${moved}.`,
  )
  chat.unmount()
  // where the gate took a provider's first model allowed for agents: that model and why, not the conversation's
  const first =
    "the first model allowed for agents on Local: no model is named for it, and none of Local's models for agents has the balanced tier"
  show([role({})], {
    onRoleModels: runs(row({ source: 'default', provider_name: 'Local', model_id: 'fake-quick', moved: first })),
  })
  await open('Reviewer')
  expect(await screen.findByText(/^Runs on/)).toHaveTextContent(
    `Runs on Local · fake-quick, thinking Auto · up to High — ${first}.`,
  )
})

test('what stands in a role’s way where it runs is said before any run, with the way to that model (B-89)', async () => {
  const why = 'The Reviewer role cannot work on Codex: write files and run commands'
  const onOpenModels = vi.fn()
  show([role({})], {
    providers: [provider('p9', 'Codex')],
    onRoleModels: runs(row({ provider_name: 'Codex', cannot_run: why })),
    onOpenModels,
  })
  const read = await open('Reviewer')
  expect(await within(read).findByText(/^It would not run now on Codex:/)).toHaveTextContent(why)
  await userEvent.click(within(read).getByRole('button', { name: 'Open it on Models' }))
  expect(onOpenModels).toHaveBeenCalledWith('p9')
})

test('a role an agent made says so; one at work, how many; one off, when it still opens', async () => {
  show([role({ id: 'r3', name: 'Forager', builtin: false, created_by_agent: true, enabled: false })], {
    onActivity: vi.fn().mockResolvedValue({ last: {}, running: { Forager: 2 } }),
  })
  const read = await open('Forager')
  expect(within(read).getByText('Created by an agent')).toBeInTheDocument()
  expect(await within(read).findByText('2 at work now.')).toBeInTheDocument()
  expect(within(read).getByText('Off: it opens only in a chat where you name it.')).toBeInTheDocument()
})

test('its category: another, one it has that is not on the list, or a new one it is put in', async () => {
  const addCategory = vi.fn().mockResolvedValue('k-new')
  const { onPatch } = show([role({ kind: 'Ship it', builtin: false })], {
    categories: [
      { key: 'build', name: 'Build', colour: 'amber' },
      { key: 'check', name: 'Check', colour: 'green' },
    ],
    categoryActions: {
      addCategory,
      changeCategory: vi.fn(),
      orderCategories: vi.fn(),
      deleteCategory: vi.fn(),
    },
  })
  await open('Reviewer')
  const category = () => screen.getByLabelText("Reviewer's category")
  expect(category()).toHaveDisplayValue('Ship it')
  await userEvent.selectOptions(category(), 'check')
  expect(onPatch).toHaveBeenLastCalledWith('r1', { kind: 'check' })
  expect(await screen.findByText('In Check now, saved.')).toBeInTheDocument()
  await userEvent.selectOptions(category(), 'New category…')
  await userEvent.type(screen.getByLabelText('Category’s name'), 'Research')
  await userEvent.click(screen.getByRole('button', { name: 'Add' }))
  expect(addCategory).toHaveBeenCalledWith('Research', 'rose')
  await waitFor(() => expect(onPatch).toHaveBeenLastCalledWith('r1', { kind: 'k-new' }))
})

const job = (over: object) => ({
  id: 'a1',
  conversation_id: 'c1',
  conversation_title: 'Paginate the notes',
  provider_name: 'Claude Code',
  model_id: 'sonnet-5-6',
  tier: 'balanced',
  status: 'completed',
  chosen_why: null,
  chosen: false,
  effort: null,
  task: 'Add pages to the notes list',
  created_at: new Date(Date.now() - 5 * 60_000).toISOString(),
  ...over,
})

test('Lately: each job as the record has it - its task, model, how hard it thought, and why; what is not on record says so', async () => {
  const onOpenConversation = vi.fn()
  const jobs = [
    job({ chosen: true, chosen_why: 'a hard bug, so a strong one', effort: 'high' }),
    job({ id: 'a2', status: 'failed', task: 'Fix the login', chosen: true }),
    job({ id: 'a3', status: 'running', task: 'Look at it', provider_name: null, model_id: null }),
  ]
  const onJobs = vi.fn().mockResolvedValue({ jobs, days30: { jobs: 12, failed: 1 } })
  show([role({})], { onJobs, onOpenConversation })
  const read = await open('Reviewer', 'Lately')
  expect(onJobs).toHaveBeenCalledWith('r1')
  expect(await within(read).findByText('12 agents in the last 30 days, 1 failed.')).toBeInTheDocument()
  const lines = within(read)
    .getAllByRole('listitem')
    .map(one => one.textContent)
  expect(lines[0]).toMatch(/^Add pages to the notes list.*sonnet-5-6 · High.*a hard bug, so a strong one$/i)
  expect(lines[1]).toContain('Its opener chose the model and gave no reason.')
  expect(lines[2]).toContain('Model not on record')
  expect(lines[2]).toContain('No model was named for the job.')
  await userEvent.click(within(read).getByRole('button', { name: 'Fix the login' }))
  expect(onOpenConversation).toHaveBeenCalledWith('c1')
  await userEvent.click(within(read).getByRole('button', { name: 'All its work, and its record by model' }))
  expect(screen.getByRole('tab', { name: 'History' })).toHaveAttribute('aria-selected', 'true')
})

test('Lately says when a role did nothing, and when its jobs could not be read', async () => {
  const { unmount } = show([role({})], {
    onJobs: vi.fn().mockResolvedValue({ jobs: [], days30: { jobs: 0, failed: 0 } }),
  })
  await open('Reviewer', 'Lately')
  expect(await screen.findByText('No agent of this role was opened in the last 30 days.')).toBeInTheDocument()
  unmount()
  show([role({})], { onJobs: vi.fn().mockRejectedValue({ detail: 'down' }) })
  await open('Reviewer', 'Lately')
  expect(await screen.findByRole('alert')).toHaveTextContent('Its latest jobs could not be read: down')
})
