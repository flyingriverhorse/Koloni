import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test } from 'vitest'
import type { Provider } from '../../api/types'
import { useApp } from '../../state/store'
import { openSettings } from '../../test-settings'
import { newChatModels, usable } from './newChat'

// Settings › How agents work › A new chat starts with (Settings in one place, slice 4): the level, Plan first and model
// every chat you start begins with.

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

const model = () => screen.getByLabelText('Model')

test('A new chat starts with: as a new KOLONİ has it - Full auto, no plan first, the Models page’s first', async () => {
  await openSettings()
  expect(screen.getByRole('radio', { name: 'Full auto' })).toBeChecked()
  expect(screen.getByRole('radio', { name: 'Nothing' })).toBeChecked()
  expect(model()).toHaveDisplayValue('The Models page’s first (now Local · small)')
  expect(screen.queryByRole('button', { name: /^Back to/ })).toBeNull()
  // (unlike the ones every chat follows: only the chats started from now on)
  expect(document.body).toHaveTextContent('A chat made before keeps its own level, Before the work starts and model')
  // (and the picture of it says so)
  const picture = within(screen.getByRole('complementary', { name: 'What it does now' }))
  expect(picture.getByRole('button', { name: /^The Orchestrator works/ })).toHaveTextContent('On Local · small')
})

test('the model is sent as its provider and name together; the Models page’s first sends both null', async () => {
  const { sent } = await openSettings()
  await userEvent.selectOptions(model(), 'Second · big')
  expect(sent.at(-1)![1]).toEqual({ new_chat_provider_id: 'second', new_chat_model_id: 'big' })
  await userEvent.selectOptions(model(), 'Second’s own default')
  expect(sent.at(-1)![1]).toEqual({ new_chat_provider_id: 'second', new_chat_model_id: null })
  await userEvent.selectOptions(model(), 'The Models page’s first (now Local · small)')
  expect(sent.at(-1)![1]).toEqual({ new_chat_provider_id: null, new_chat_model_id: null })
})

test('a model that cannot be used now stays chosen and says so; a new chat starts on the Models page’s first', async () => {
  const { sent } = await openSettings({ new_chat_provider_id: 'second', new_chat_model_id: 'old' })
  expect(model()).toHaveDisplayValue('old (cannot be used now)')
  expect(screen.getByText(/^Your choice, old, cannot be used now/)).toBeVisible()
  expect(screen.getByRole('button', { name: /^The Orchestrator works/ })).toHaveTextContent('On Local · small')
  expect(sent).toEqual([])
})

test('the Model list: each switched-on provider’s default, then each model of its list that is on', () => {
  expect(newChatModels([local, second, off])).toEqual([
    ['local\n', 'Local · small (default)'],
    ['second\n', 'Second’s own default'],
    ['second\nbig', 'Second · big'],
  ])
})

test('the Model list: a CLI’s default is the model KOLONİ picks of its list, so that name is there twice - what follows the default says so', async () => {
  const cli = provider({
    id: 'cli',
    name: 'Claude Code',
    kind: 'claude_cli',
    models: [
      { name: 'opus', agents: true, tier: 'strongest' },
      { name: 'sonnet', agents: true, tier: 'balanced' },
    ],
  })
  expect(newChatModels([cli])).toEqual([
    ['cli\n', 'Claude Code · sonnet (default)'],
    ['cli\nopus', 'Claude Code · opus'],
    ['cli\nsonnet', 'Claude Code · sonnet'],
  ])
  useApp.setState({ providers: [cli] })
  const { sent } = await openSettings()
  const labels = within(model())
    .getAllByRole('option')
    .map(one => one.textContent)
  expect(new Set(labels).size).toBe(labels.length)
  await userEvent.selectOptions(model(), 'Claude Code · sonnet')
  expect(sent.at(-1)![1]).toEqual({ new_chat_provider_id: 'cli', new_chat_model_id: 'sonnet' })
  await userEvent.selectOptions(model(), 'Claude Code · sonnet (default)')
  expect(sent.at(-1)![1]).toEqual({ new_chat_provider_id: 'cli', new_chat_model_id: null })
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

test('a model its provider does not run with stays chosen and says so', async () => {
  useApp.setState({ providers: [local, { ...second, only_listed: true, default_model: 'small' }] })
  await openSettings({ new_chat_provider_id: 'second', new_chat_model_id: null })
  expect(model()).toHaveDisplayValue('Second’s own default (cannot be used now)')
  expect(screen.getByText(/the provider does not run with it/)).toBeVisible()
})
