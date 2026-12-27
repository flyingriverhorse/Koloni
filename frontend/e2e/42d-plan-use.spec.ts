import { expect, type APIRequestContext, test } from './fixtures'
import { OWN, openFreshConversation, answerAsk } from './helpers'

// K-42d-sag: the top bar says how much of a plan's 5 hours is left. No CLI is run: the providers' commands do not
// exist, and their last readings are answered in the page.
const PLANS = [
  { name: 'Claude Code 42d', kind: 'claude_cli', used: 42 },
  { name: 'Codex 42d', kind: 'codex_cli', used: 8 },
]

/** No provider of this spec is left: the specs after this one share the backend. */
async function clean(request: APIRequestContext) {
  for (const provider of await (await request.get('/api/providers')).json())
    if (PLANS.some(plan => plan.name === provider.name))
      await request.delete(`/api/providers/${provider.id}`, { headers: OWN })
}

test.beforeEach(async ({ request }) => clean(request))
test.afterEach(async ({ request }) => clean(request))

test('at 700 px the top bar shows what is left of the plans beside a turn, all on the screen, and opens Usage', async ({
  page,
  request,
}) => {
  await page.setViewportSize({ width: 700, height: 800 })
  for (const plan of PLANS) {
    const made = await request.post('/api/providers', {
      headers: OWN,
      data: { name: plan.name, kind: plan.kind, executable: 'no-such-cli-for-42d' },
    })
    expect(made.ok()).toBe(true)
    const id = (await made.json()).id as string
    await page.route(
      url => url.pathname === `/api/providers/${id}/limits`,
      route =>
        route.fulfill({
          json: {
            unknown: null,
            read_at: new Date().toISOString(),
            source: null,
            plan: null,
            windows: [{ name: null, minutes: 300, used_percent: plan.used, resets_at: null, stale: false }],
            credits: null,
          },
        }),
    )
  }
  await openFreshConversation(page)
  // (0.2.1's k-yol-kartsiz: the fake Orchestrator asks before it changes .github/AGENTS.md; the turn waits for you.)
  await page.getByLabel('Message', { exact: true }).fill('flip the agents file, 42d')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const bar = page.getByRole('banner')
  const use = bar.getByRole('button', {
    name: /^Left on your plans: .*Claude Code 42d 58% left of 5 hours; Codex 42d 92% left of 5 hours/,
  })
  await expect(use).toContainText('Claude Code 42d58%Codex 42d92%')
  const state = bar.locator('[data-run="waiting_approval"]')
  await expect(state).toBeVisible()
  // It fits: nothing on the right is pushed past the window's edge.
  for (const each of [use, state, bar.getByRole('button', { name: 'Help' })]) {
    const at = (await each.boundingBox())!
    expect(at.x + at.width).toBeLessThanOrEqual(700)
  }

  // (The file is left as it was.)
  await answerAsk(page.getByRole('region', { name: 'Chat' }))
  await expect(page.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible()

  await use.click()
  await page.getByRole('dialog', { name: 'What is left' }).getByRole('button', { name: 'Open Usage' }).click()
  await expect(page.getByRole('region', { name: 'What is left' })).toContainText('Claude Code 42d')
})
