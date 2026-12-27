import { readFileSync, writeFileSync } from 'node:fs'
import { expect, type APIRequestContext, test } from './fixtures'
import { OWN, openFreshConversation, rail, shot } from './helpers'
import { CLAUDE_PLAN, FAKE_AGY, FAKE_CLAUDE } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

const USAGE = {
  rate_limits_available: true,
  rate_limits: {
    five_hour: { utilization: 0, resets_at: null },
    seven_day: { utilization: 73, resets_at: new Date(Date.now() + 3 * 86400_000).toISOString() },
  },
}
const NAMES = ['Limits Claude', 'Limits agy', 'Limits Codex']

// The backend is shared: the providers made here are not left for whatever runs after.
async function remove(request: APIRequestContext) {
  for (const provider of await (await request.get('/api/providers')).json())
    if (NAMES.includes(provider.name)) await request.delete(`/api/providers/${provider.id}`, { headers: OWN })
}

test.beforeEach(async ({ request }) => {
  await remove(request)
  // Stand-ins for the CLIs: nothing is started for this page, and no real CLI is near it.
  // (Codex's command is one that is not there: asked afresh, it is looked for, not found, and
  // nothing is started - no stand-in for its app-server, whose line would carry the skills of
  // whoever runs the test.)
  for (const [name, kind, executable] of [
    ['Limits Claude', 'claude_cli', FAKE_CLAUDE],
    ['Limits agy', 'agy_cli', FAKE_AGY],
    ['Limits Codex', 'codex_cli', 'no-such-codex-for-the-limits-test'],
  ])
    expect((await request.post('/api/providers', { headers: OWN, data: { name, kind, executable } })).ok()).toBeTruthy()
})

test.afterEach(async ({ request }) => {
  await remove(request)
})

test('the Usage page says what each CLI says of its plan, and what is not known is not made up', async ({ page }) => {
  const afresh: string[] = []
  page.on('request', request => {
    if (request.url().endsWith('/limits/check')) afresh.push(request.method())
  })
  await openFreshConversation(page)
  await rail(page, 'Usage').click()
  const limits = page.getByRole('region', { name: 'What is left' })
  const reading = page.getByRole('region', { name: 'Reading' })
  /** Presses a plan's jar and gives its reading. */
  const read = async (name: string) => {
    if (!(await reading.getByRole('heading', { name, level: 3 }).isVisible()))
      await limits.getByRole('button', { name: new RegExp(`^${name}\\.`) }).click()
    await expect(reading.getByRole('heading', { name, level: 3 })).toBeVisible()
    return reading
  }
  // (Claude Code and agy say their plan without a turn: the top bar's look has them read in the background. This Claude
  // Code does not know the request yet: nothing is known, and no run is made to find out.)
  await expect(limits.getByRole('button', { name: 'Limits Claude. Not read, so no level', exact: true })).toBeVisible()
  // Codex is looked for as the page is, once: its reading says it was not read, or already why.
  await expect(await read('Limits Codex')).toContainText(/Not read yet|the codex command was not found/)
  expect(afresh).toEqual([])
  // A model server is not a CLI on a plan: it has no jar.
  await expect(limits.getByText('Local', { exact: true })).toHaveCount(0)
  const plan = readFileSync(CLAUDE_PLAN, 'utf8')
  try {
    writeFileSync(CLAUDE_PLAN, JSON.stringify({ ...JSON.parse(plan), usage: USAGE }))
    await limits.getByRole('button', { name: 'Check now' }).click()
    // Claude Code asked (`get_usage`): a window that has not begun is full, and the week as it says it.
    await expect(
      limits.getByRole('button', { name: /^Limits Claude\. Week: 27% left.*5 hours: 100% left/ }),
    ).toBeVisible()
    await expect(limits.getByRole('button', { name: 'Check now' })).toBeEnabled()
  } finally {
    writeFileSync(CLAUDE_PLAN, plan)
  }
  // Only now is anything read afresh - from the app's own page, which the server takes it from.
  await expect(await read('Limits Codex')).toContainText('Not known: the codex command was not found')
  // agy's /quota, from its stand-in (tests/fake_agy_cli.py): a week of its Gemini models, by their name.
  await expect(limits.getByRole('button', { name: /^Limits agy\. Gemini Models this week: 92% left/ })).toBeVisible()
  await expect(await read('Limits Claude')).toContainText('Read just now')
  expect(afresh.length).toBeGreaterThan(0)
  expect(new Set(afresh)).toEqual(new Set(['POST']))
  await shot(page, '25a-plan-limits')
})
