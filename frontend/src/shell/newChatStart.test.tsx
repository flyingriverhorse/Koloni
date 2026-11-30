import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import type { Provider } from '../api/types'
import { NO_CHECKS_AT_FULL_AUTO } from '../chat/levels'
import { useApp } from '../state/store'
import { renderApp } from './appHarness'
import { newChatModels, newChatSaid, usable } from './sections/NewChatStart'

// Settings › How agents work › A new chat starts with (Settings in one place, slice 4): the level, Plan first, model and
// "Orchestrator model: automatic" every chat you start begins with.

const provider = (over: Partial<Provider>): Provider => ({
  id: 'x',
  name: 'X',
  kind: 'openai_compat',
  base_url: 'http://127.0.0.1:9/v1',
  default_model: null,
  executable: null,
  mode: null,
  options: null,
  for_agents: true,
  note: null,
  models: [],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: 't',
  updated_at: 't',
  ...over,
})
const local = provider({ id: 'local', name: 'Local', default_model: 'small' })
const second = provider({
  id: 'second',
  name: 'Second',
  position: 1,
  models: [
    { name: 'big', agents: true },
    { name: 'old', agents: true, enabled: false },
  ],
})
const off = provider({ id: 'off', name: 'Off', default_model: 'tiny', position: 2, enabled: false })

beforeEach(() => useApp.setState({ providers: [local, second, off] }))

const group = () => screen.getByRole('group', { name: 'A new chat starts with' })

test('A new chat starts with: as a new KOLONİ has it - Ask before changes, no Plan first, the Models page’s first, not automatic; nothing to save', () => {
  renderApp(vi.fn())
  expect(within(group()).getByLabelText('Permission level')).toHaveValue('ask')
  expect(within(group()).getByRole('checkbox', { name: /^Plan first/ })).not.toBeChecked()
  expect(within(group()).getByLabelText('Model')).toHaveDisplayValue('Models page’s first (now: Local · small)')
  expect(within(group()).getByRole('checkbox', { name: /^Orchestrator model: automatic/ })).not.toBeChecked()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(document.querySelector('.set-said')!.textContent).toContain('A new chat starts at Ask before changes.')
  // (unlike the rows over it, which every chat follows: only the chats started from now on)
  expect(
    screen.getByText(
      'Only chats you start from now on. A chat made before keeps its own level, Plan first and model - change those under its message box.',
    ),
  ).toBeVisible()
})

test('each of the four is sent when changed, the model as its provider and name; the Models page’s first sends both null', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
  await userEvent.selectOptions(within(group()).getByLabelText('Permission level'), 'auto_edit')
  await userEvent.click(within(group()).getByRole('checkbox', { name: /^Plan first/ }))
  await userEvent.selectOptions(within(group()).getByLabelText('Model'), 'Second · big')
  await userEvent.click(within(group()).getByRole('checkbox', { name: /^Orchestrator model: automatic/ }))
  expect(screen.getByRole('status')).toHaveTextContent('New chats’ permission level')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({
    new_chat_mode: 'auto_edit',
    new_chat_plan_first: true,
    new_chat_provider_id: 'second',
    new_chat_model_id: 'big',
    new_chat_lead_auto: true,
  })
  await userEvent.selectOptions(within(group()).getByLabelText('Model'), 'Second’s own default')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ new_chat_provider_id: 'second', new_chat_model_id: null })
  await userEvent.selectOptions(within(group()).getByLabelText('Model'), 'Models page’s first (now: Local · small)')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ new_chat_provider_id: null, new_chat_model_id: null })
})

test('Full auto says commands run on this machine without asking, in every chat you start', () => {
  renderApp(vi.fn(), { new_chat_mode: 'full_auto' })
  expect(screen.getByText('Commands run on this machine without asking. In every chat you start.')).toBeVisible()
  expect(screen.queryByText(NO_CHECKS_AT_FULL_AUTO)).toBeNull() // (After a change is not Nothing)
})

test('Full auto with After a change at Nothing says what the level menu says: nothing checks the changes', async () => {
  renderApp(vi.fn(), { after_change: 'nothing' })
  expect(screen.queryByText(NO_CHECKS_AT_FULL_AUTO)).toBeNull()
  await userEvent.selectOptions(within(group()).getByLabelText('Permission level'), 'full_auto')
  expect(within(group()).getByText(NO_CHECKS_AT_FULL_AUTO)).toBeVisible()
})

test('a model that cannot be used now stays chosen and says so; a new chat starts on the Models page’s first', () => {
  renderApp(vi.fn(), { new_chat_provider_id: 'second', new_chat_model_id: 'old' })
  expect(within(group()).getByLabelText('Model')).toHaveDisplayValue('old (cannot be used now)')
  expect(screen.getByText(/^Your choice, old, cannot be used now/)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(document.querySelector('.set-said')!.textContent).toContain('A new chat starts at Ask before changes.')
})

test('the section’s sentence says what a new chat starts with', () => {
  renderApp(vi.fn(), {
    new_chat_mode: 'auto_edit',
    new_chat_plan_first: true,
    new_chat_provider_id: 'second',
    new_chat_model_id: 'big',
    new_chat_lead_auto: true,
  })
  expect(document.querySelector('.set-said')!.textContent).toContain(
    'A new chat starts at Auto-edit files, planning first, on Second · big, its Orchestrator’s model chosen for each message.',
  )
})

test('the Model list: each switched-on provider’s default, then each model of its list that is on', () => {
  expect(newChatModels([local, second, off])).toEqual([
    ['local\n', 'Local · small'],
    ['second\n', 'Second’s own default'],
    ['second\nbig', 'Second · big'],
  ])
})

test('usable as the server’s is_on: a gone provider, one switched off, a model row switched off are not', () => {
  const all = [local, second, off]
  expect(usable(all, 'gone', null)).toBe(false)
  expect(usable(all, 'off', null)).toBe(false)
  expect(usable(all, 'second', 'old')).toBe(false)
  expect(usable(all, 'second', 'big')).toBe(true)
  expect(usable(all, 'local', null)).toBe(true)
  // (every row off and no default: its own default cannot run either)
  const allOff = provider({ id: 'a', models: [{ name: 'm', agents: true, enabled: false }] })
  expect(usable([allOff], 'a', null)).toBe(false)
})

test('usable as the server’s allowed: "Only these models" runs only a listed one, an Anthropic provider only a named one', () => {
  const only = provider({ id: 'o', default_model: 'small', only_listed: true, models: [{ name: 'big', agents: true }] })
  expect(usable([only], 'o', null)).toBe(false) // (its default is not listed)
  expect(usable([only], 'o', 'big')).toBe(true)
  expect(usable([only], 'o', 'other')).toBe(false)
  const claude = provider({ id: 'c', kind: 'anthropic' })
  expect(usable([claude], 'c', null)).toBe(false)
  expect(usable([claude], 'c', 'sonnet')).toBe(true)
  expect(usable([{ ...claude, default_model: 'sonnet' }], 'c', null)).toBe(true)
  // (a CLI with no default runs the model KOLONİ names for it, `runsOn`: listed)
  const cli = provider({ id: 'k', kind: 'claude_cli', only_listed: true, models: [{ name: 'haiku', agents: true }] })
  expect(usable([cli], 'k', null)).toBe(true)
})

test('a model its provider does not run with stays chosen and says so', () => {
  useApp.setState({ providers: [local, { ...second, only_listed: true, default_model: 'small' }] })
  renderApp(vi.fn(), { new_chat_provider_id: 'second', new_chat_model_id: null })
  expect(within(group()).getByLabelText('Model')).toHaveDisplayValue('Second’s own default (cannot be used now)')
  expect(screen.getByText(/the provider does not run with it/)).toBeVisible()
})

test('the sentence leaves out what a new chat does not start with', () => {
  expect(newChatSaid({ mode: 'ask', planFirst: false, model: null, auto: false })).toBe(
    'A new chat starts at Ask before changes.',
  )
  expect(newChatSaid({ mode: 'full_auto', planFirst: false, model: 'Local · small', auto: false })).toBe(
    'A new chat starts at Full auto, on Local · small.',
  )
})
