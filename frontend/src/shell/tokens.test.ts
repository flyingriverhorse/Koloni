import { expect, test } from 'vitest'
import type { Run } from '../api/types'
import { agent } from '../test-fixtures'
import { money } from '../usage/cost'
import { cached, cents, contextOf, spent, tokens } from './tokens'

const run = (input: number | null, output: number | null) => ({ input_tokens: input, output_tokens: output }) as Run

test('reported counts are shown; missing ones say unknown, never zero', () => {
  expect(tokens(run(1204, 380))).toBe('in 1,204 · out 380')
  expect(tokens(run(null, null))).toBe('tokens unknown')
  expect(tokens(run(50, null))).toBe('in 50 · out unknown')
  expect(tokens(run(0, 0))).toBe('in 0 · out 0')
})

test('what was read from a cache and written to it is told where known, and nothing where not', () => {
  const told = (read: number | null, written: number | null) =>
    cached({ cache_read_tokens: read, cache_write_tokens: written })
  expect(told(400000, 500000)).toBe('400,000 read again from the cache · 500,000 written to it')
  expect(told(64, null)).toBe('64 read again from the cache')
  expect(told(null, 30)).toBe('30 written to the cache')
  expect(told(0, 0)).toBe('0 read again from the cache · 0 written to it')
  expect(told(null, null)).toBeNull()
})

test('what Copilot spent is told in AI credits where it said them, else in premium requests, and nothing where it said neither', () => {
  const told = (nano: number | null, premium: number | null) =>
    spent({ nano_aiu: nano, premium_requests: premium, list_cost: null })
  expect(told(448558500, 2)).toBe('0.45 AI credits')
  expect(told(3_250_000_000, null)).toBe('3.25 AI credits')
  expect(told(5000, null)).toBe('< 0.01 AI credits')
  expect(told(null, 2)).toBe('2 premium requests')
  expect(told(null, 1)).toBe('1 premium request')
  expect(told(null, 0.33)).toBe('0.33 premium requests')
  expect(told(null, null)).toBeNull()
})

test('what Claude Code says it cost is its worth at list prices, never said as billed, and nothing where it said none', () => {
  const told = (list_cost: number | null) => spent({ nano_aiu: null, premium_requests: null, list_cost })
  expect(told(0.00180781)).toBe('worth ≈ 0.0018 USD at list prices')
  expect(told(0.4667)).toBe('worth ≈ 0.47 USD at list prices')
  expect(told(1.5)).toBe('worth ≈ 1.50 USD at list prices')
  expect(told(0.00001)).toBe('worth < 0.0001 USD at list prices')
  expect(told(null)).toBeNull()
})

test('what a context holds: its CLI’s word live, then on record; never a native or session CLI’s summed tokens in', () => {
  const of = (over: Parameters<typeof agent>[2], live?: { used: number; window: number }) =>
    contextOf(agent('r', 'completed', over), live && { context: live, plan: null })
  const said = { cli_context_used: 8942, cli_context_window: 272000 }
  // (Copilot's: its record's own window is its role's, where set, and its tokens in are its calls' added up.)
  const copilot = { provider_mode: 'native', input_tokens: 350000, context_window: 100000 }
  expect(of({ ...copilot, ...said })).toEqual({ used: 8942, window: 272000 })
  expect(of({ ...copilot, ...said }, { used: 9, window: 10 })).toEqual({ used: 9, window: 10 })
  expect(of(copilot)).toEqual({ used: null, window: 100000 })
  expect(of({ ...copilot, provider_mode: 'session' })).toEqual({ used: null, window: 100000 })
  // (A server not started again since the upgrade says none of the three.)
  const older = { cli_context_used: undefined, cli_context_window: undefined }
  expect(of({ input_tokens: 620, context_window: 1000, ...older })).toEqual({ used: 620, window: 1000 })
  expect(spent({ nano_aiu: null, premium_requests: null, list_cost: undefined! })).toBeNull()
  // An API's, and a CLI's single step: what its last step sent.
  expect(of({ input_tokens: 620, context_window: 1000 })).toEqual({ used: 620, window: 1000 })
  expect(of({ provider_mode: 'step', input_tokens: 620, context_window: 1000 })).toEqual({ used: 620, window: 1000 })
  expect(of({ provider_mode: 'step', input_tokens: 620 })).toEqual({ used: null, window: null })
})

test('K-r152: a turn where some agents said no tokens says what was said, at least, and how many did not', async () => {
  const { agent, convState, run: aRun } = await import('../test-fixtures')
  const { partTokens } = await import('./tokens')
  const turn = aRun('r', 'completed')
  const said = (id: string, input: number | null, output: number | null) =>
    agent('r', 'failed', { id, input_tokens: input, output_tokens: output })
  const conv = (...agents: ReturnType<typeof said>[]) => convState({ runs: [turn], agents })
  expect(
    partTokens(
      conv(said('a', 270000, 7000), said('b', null, null), said('c', null, null), said('d', null, null)),
      turn,
    ),
  ).toBe('≥ 277k tokens · 3 unknown')
  expect(partTokens(conv(said('a', 900, 1), said('b', null, null)), turn)).toBe('≥ 901 tokens · 1 unknown')
  // All said, or none: said as before.
  expect(partTokens(conv(said('a', 1, 2)), turn)).toBeNull()
  expect(partTokens(conv(said('a', null, null)), turn)).toBeNull()
})

test('an amount of money never reads as nothing where it is something', () => {
  expect([0, 0.00004, 0.0018, 0.4667, 1234.5].map(cents)).toEqual(['0.00', '< 0.0001', '0.0018', '0.47', '1,234.50'])
  expect(money({ amount: 0.00004, currency: 'USD' })).toBe('< 0.0001 USD')
  expect(money({ amount: 0.00004, currency: 'USD', at_least: true })).toBe('≥ 0.00 USD')
})
