import { expect, test } from 'vitest'
import type { Availability, Limits, ModelLately, ModelsKnown, Provider } from '../api/types'
import { endOf, goodFor, jarOf, jobsSaid, tokens, usableOf, whyOf } from './modelText'

type Job = ModelLately['jobs'][number]
const job = (over: Partial<Job>): Job => ({
  agent_id: 'a1',
  run_id: 'r1',
  conversation_id: 'c1',
  role_name: 'Coder',
  job: null,
  task: 'Split the sign-in',
  status: 'completed',
  stopped_by_koloni: false,
  created_at: '2026-12-26T10:00:00Z',
  effort: null,
  chosen: false,
  by: null,
  why: null,
  taken: null,
  ...over,
})

test('why a model was picked is its opener’s own words; with none, only what the record says - never a reason made up', () => {
  expect(whyOf(job({ chosen: true, effort: 'high', why: 'a hard refactor' }))).toBe('High thinking. a hard refactor')
  expect(whyOf(job({ chosen: true }))).toBe('Picked by name; no reason was written.')
  expect(whyOf(job({ by: 'role' }))).toBe('It is its role’s own model.')
  expect(whyOf(job({ by: 'goes_on' }))).toBe('It went on with work of its own.')
  expect(whyOf(job({ by: 'order' }))).toBe('No model was named, so it was next in line.')
  expect(whyOf(job({}))).toBe('No model was named.')
})

test('what became of a job: its changes where they were asked for, else how it ended', () => {
  expect(endOf(job({ taken: 'applied' }))).toEqual(['taken in', 'good'])
  expect(endOf(job({ taken: 'rejected' }))).toEqual(['turned down', 'bad'])
  expect(endOf(job({ taken: 'pending' }))).toEqual(['waits for you', 'plain'])
  expect(endOf(job({ status: 'failed' }))[1]).toBe('bad')
  expect(endOf(job({ status: 'cancelled', stopped_by_koloni: true }))).toEqual(['stopped by KOLONİ', 'bad'])
})

test('a few jobs are said to be few: a count, never a rate', () => {
  const said = (count: number) => jobsSaid({ count, days: 30, jobs: [] })
  expect(said(0)).toBe('No jobs yet.')
  expect(said(1)).toBe('1 job in 30 days: too few to say much')
  expect(said(12)).toBe('12 jobs in 30 days')
})

const provider = (over: Partial<Provider>) =>
  ({
    id: 'p1',
    name: 'Codex',
    kind: 'codex_cli',
    base_url: null,
    for_agents: true,
    enabled: true,
    plan: true,
    models: [],
    ...over,
  }) as unknown as Provider
const model = (over: Partial<Provider['models'][number]>) => ({
  name: 'm',
  note: null,
  tier: null,
  agents: true,
  ...over,
})
const read = (own: Partial<Availability['models'][number]>[], over: Partial<Availability> = {}) =>
  ({ installed: true, signed_in: true, models: own, ...over }) as unknown as Availability
const known = { models: [], stock_notes: ['Fast and cheap'] } as unknown as ModelsKnown

test('what a model is good for: your word, its own list’s, the catalogue’s, else asked for', () => {
  const own = read([{ name: 'm', note: 'For everyday tasks', source: 'Codex’s own list' }])
  expect(goodFor(provider({}), model({ note: 'typos only' }), known, own)).toEqual({
    from: 'you',
    text: 'You: typos only',
  })
  expect(goodFor(provider({}), model({}), known, own)).toEqual({
    from: 'own',
    text: 'Codex’s own list: For everyday tasks',
  })
  // A note a fill wrote is not the user's word.
  expect(goodFor(provider({}), model({ note: 'Fast and cheap' }), known, null)).toEqual({
    from: 'catalogue',
    text: 'Catalogue: Fast and cheap',
  })
  expect(goodFor(provider({}), model({}), known, null).text).toBe('Say what it is good for')
  expect(goodFor(provider({}), model({ agents: false }), known, null).text).toBe('Only you pick it, in a chat.')
})

test('usable or why not, only from what was read', () => {
  const said = (over: Partial<Provider>, one = model({}), avail: Availability | null | undefined = read([])) =>
    usableOf(provider(over), one, avail)
  expect(said({}, model({}), read([{ name: 'm', state: 'usable' }]))).toEqual(['yes', 'usable'])
  expect(said({}, model({}), read([{ name: 'm', state: 'unusable' }]))).toEqual(['no', 'not offered now'])
  expect(said({})).toEqual(['what', 'not checked yet'])
  expect(said({}, model({}), read([], { signed_in: false }))).toEqual(['no', 'not signed in'])
  expect(said({ enabled: false })).toEqual(['off', 'provider off'])
  expect(said({}, model({ enabled: false }))).toEqual(['off', 'switched off'])
  expect(said({}, model({ enabled: false, off_why: 'refused' }))).toEqual(['off', 'not on your plan'])
})

const limits = (over: Partial<Limits>): Limits =>
  ({
    unknown: null,
    read_at: new Date().toISOString(),
    source: null,
    plan: null,
    windows: [],
    credits: null,
    ...over,
  }) as Limits
const week = { name: null, minutes: 10080, used_percent: 58, resets_at: null, stale: false }

test('a jar holds what is LEFT, with the credits its CLI said; what is not known has no level', () => {
  const jar = (over: Partial<Limits>, on: Partial<Provider> = {}) =>
    jarOf(provider(on), { limits: limits(over), avail: read([]) })
  expect(jar({ windows: [week] })).toMatchObject({ left: 42, big: '42%', under: 'left this week' })
  expect(jar({ windows: [week] })).not.toHaveProperty('credits')
  const credits = { has_credits: true, unlimited: false, balance: '15462' }
  expect(jar({ windows: [week], credits }).credits).toMatch(/^\+ 15.?462 credits$/)
  // (A balance the CLI itself says is not in use is not shown.)
  expect(jar({ windows: [week], credits: { ...credits, has_credits: false } })).not.toHaveProperty('credits')
  expect(jar({}, {})).toMatchObject({ left: null, big: '?' })
  expect(jar({ windows: [{ ...week, stale: true }] })).toMatchObject({
    left: null,
    big: '?',
    under: 'read too long ago',
  })
  expect(jar({ windows: [week] }, { step_down_at: 80 }).mark).toBe(20)
  expect(jarOf(provider({}), { avail: read([], { signed_in: false }) })).toMatchObject({ left: null, big: '!' })
  // No plan, no honey.
  expect(jarOf(provider({ kind: 'openai_compat', base_url: 'http://127.0.0.1:8080/v1' }), {})).toMatchObject({
    left: 0,
    big: 'free',
  })
})

test('a window in tokens is short', () => {
  expect([272000, 1000000, 1050000].map(tokens)).toEqual(['272k', '1M', '1.1M'])
})
