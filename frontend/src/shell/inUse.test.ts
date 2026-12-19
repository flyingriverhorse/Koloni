import { expect, test } from 'vitest'
import type { Conversation, Provider, Role, RoleModel, Tiers } from '../api/types'
import { conversation } from '../test-fixtures'
import { type Known, inUseBy } from './inUse'

const providers = [
  { id: 'p-local', name: 'Local' },
  { id: 'p-copilot', name: 'Copilot' },
  { id: 'p-claude', name: 'Claude Code' },
] as Provider[]
const everyone = providers.map(one => one.name)
const role = (name: string, over: Partial<Role> = {}) =>
  ({ name, builtin: false, enabled: true, tier: 'balanced', provider_id: null, ...over }) as Role
const row = (name: string, provider_name: string, over: Partial<RoleModel> = {}) =>
  ({ role: name, provider_name, cannot_run: null, pick_from: everyone, ...over }) as RoleModel
const lead = role('Lead', { builtin: true, tier: null })
const chat = (over: Partial<Conversation> = {}) => ({ ...conversation, ...over })
const known = (roles: Role[], over: Partial<Known> = {}): Known => ({
  roles,
  providers,
  tiers: null,
  ...over,
})
const ids = (c: Conversation, rows: RoleModel[], k: Known) => inUseBy(c, rows, k).ids

test("sample A's first situation: the chat follows the default (Local), its Orchestrator and roles run elsewhere - Local is not in use", () => {
  const rows = [row('Lead', 'Copilot'), row('Coder', 'Claude Code'), row('Reviewer', 'Claude Code')]
  expect(inUseBy(chat(), rows, known([lead, role('Coder'), role('Reviewer')]))).toEqual({
    ids: ['p-copilot', 'p-claude'],
    cannot: [],
  })
})

test('a role that falls back to the default brings it in; a provider the user chose for the chat is in use whatever the roles run on', () => {
  expect(ids(chat(), [row('Lead', 'Copilot'), row('Coder', 'Local')], known([lead, role('Coder')]))).toEqual([
    'p-local',
    'p-copilot',
  ])
  expect(ids(chat({ provider_id: 'p-claude' }), [row('Lead', 'Copilot')], known([lead]))).toEqual([
    'p-claude',
    'p-copilot',
  ])
})

test('a role that is off is not opened: its provider is not in use; any role that is on is - an old chat’s teams fence none', () => {
  const roles = [lead, role('Coder', { enabled: false }), role('Writer'), role('Tester')]
  const rows = [row('Lead', 'Copilot'), row('Coder', 'Local'), row('Writer', 'Claude Code'), row('Tester', 'Copilot')]
  // (As an older server still sends a chat's teams: the page reads none of it.)
  const old = chat({ teams_mode: 'manual', teams: [{ team_id: 't-docs' }] } as Partial<Conversation>)
  expect(ids(old, rows, known(roles))).toEqual(['p-copilot', 'p-claude'])
})

test('the Planner, which the Lead may open any time, always counts', () => {
  const roles = [lead, role('Planner', { builtin: true, enabled: false })]
  const rows = [row('Lead', 'Copilot'), row('Planner', 'Claude Code')]
  expect(ids(chat(), rows, known(roles))).toEqual(['p-copilot', 'p-claude'])
})

test("each tier's first model a job may be given counts: a role's range where the Lead picks - none for the Lead (0.2.0: a chat stored as automatic is no more)", () => {
  const model = (provider_name: string, agents = true) => ({ provider_id: '', provider_name, model: 'm', agents })
  const tiers = {
    fast: [model('Local', false), model('Claude Code')],
    balanced: [model('Copilot')],
    strongest: [model('Local')],
  } as Tiers
  const rows = [row('Lead', 'Copilot'), row('Coder', 'Copilot')]
  const coder = role('Coder', { tier: null, tier_min: 'fast', tier_max: 'balanced' })
  // the Lead runs where its row says; the Coder's range: fast (Local is off for agents: Claude Code) and balanced
  expect(ids(chat(), rows, known([lead, coder], { tiers }))).toEqual(['p-copilot', 'p-claude'])
  // a role of one tier always, or with a model of its own, is never given another
  expect(
    ids(chat(), [row('Coder', 'Copilot')], known([role('Coder', { tier: null, provider_id: 'p-copilot' })], { tiers })),
  ).toEqual(['p-copilot'])
})

test('a role in use that cannot run where it would is said, by what the screen calls it; one not in use is not', () => {
  const rows = [
    row('Lead', 'Copilot', { cannot_run: 'Copilot runs only the models listed for it' }),
    row('Coder', 'Local', { cannot_run: 'nope' }),
  ]
  expect(inUseBy(chat(), rows, known([lead, role('Coder', { enabled: false })])).cannot).toEqual([
    { who: 'Orchestrator', why: 'Copilot runs only the models listed for it' },
  ])
})
