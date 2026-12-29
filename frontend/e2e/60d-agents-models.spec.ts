import { expect, type APIRequestContext, test } from './fixtures'
import { contrasts, editRole, faintModels, openFreshConversation, OWN, rail, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// Slice 60d: with no model given a tier every role runs on the conversation's model; a line on
// Models says so, and one preview fills every provider's tiers from the catalogue, saved only on
// Save. Each role then says what it runs on. No CLI is run (the one added has no command on this
// machine) and nothing leaves the machine.
const NAME = 'Claude Code 60d'
type Kept = { id: string; name: string; models: unknown[]; for_agents: boolean }
let kept: Kept[] = []

async function remove(request: APIRequestContext) {
  for (const provider of await (await request.get('/api/providers')).json())
    if (provider.name === NAME) await request.delete(`/api/providers/${provider.id}`, { headers: OWN })
}

test.beforeEach(async ({ request }) => {
  await remove(request)
  // Every provider as it was, to be put back; and none with a tier, which is what the line is for.
  kept = await (await request.get('/api/providers')).json()
  for (const p of kept)
    await request.patch(`/api/providers/${p.id}`, {
      headers: OWN,
      data: { models: (p.models as { name: string }[]).map(m => ({ ...m, tier: null })) },
    })
  const made = await request.post('/api/providers', {
    headers: OWN,
    data: { name: NAME, kind: 'claude_cli', executable: 'no-such-claude-for-60d' },
  })
  expect(made.ok()).toBeTruthy()
})

test.afterEach(async ({ request }) => {
  await remove(request)
  for (const p of kept)
    await request.patch(`/api/providers/${p.id}`, {
      headers: OWN,
      data: { models: p.models, for_agents: p.for_agents },
    })
})

for (const theme of ['light', 'dark'] as const) {
  test(`no tier: one preview fills them, Save gives a fast model, and each role says what it runs on (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    await page.getByRole('button', { name: 'Models', exact: true }).click()
    // (The spare order's lists are folded.)
    await page.getByText('If a model cannot run: who is next').click()
    const none = page.getByText('No model has a tier yet. Fill the tiers from the catalogue')
    await expect(none).toBeVisible()

    // The preview: every provider, its models and tiers, the tick; nothing changes before Save.
    await page.getByRole('button', { name: 'Fill tiers from the catalogue' }).click()
    const preview = page.getByRole('region', { name: 'Tiers from the catalogue' })
    await expect(page.getByRole('heading', { name: 'Tiers from the catalogue' })).toBeFocused()
    // Its command is not on this machine, so it comes unticked: ticked here, by hand.
    const tick = preview.getByLabel(`Agents may use this provider: ${NAME}`)
    await expect(tick).not.toBeChecked()
    await tick.check()
    await expect(preview.getByLabel(`Tier of haiku on ${NAME}`)).toHaveValue('fast')
    await shot(preview, `60d-preview-${theme}`)
    expect((await preview.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    // A window 1024 px wide: the page never scrolls sideways.
    await page.setViewportSize({ width: 1024, height: 900 })
    await shot(page, `60d-preview-1024-${theme}`)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false)
    await page.setViewportSize({ width: 1440, height: 900 })
    await preview.getByRole('button', { name: 'Save these tiers' }).click()
    await expect(preview).toBeHidden()
    await expect(none).toBeHidden()
    await expect(page.getByRole('status').filter({ hasText: /^The tiers are saved/ })).toBeAttached()

    // With no tier given for the job a role runs on the balanced model now; its first answer says so, and why.
    await page.getByRole('button', { name: 'Agents', exact: true }).click()
    await editRole(page, 'Researcher', 'tiers')
    await expect(page.getByRole('complementary', { name: 'Role Researcher' })).toContainText(
      'Which modelOrchestrator · fast–strongest',
    )
    await expect(page.locator('.role-runs')).toContainText(`Runs on ${NAME} · `)
    await expect(page.locator('.role-runs')).toContainText('the first balanced model of your team guide')
    await editRole(page, 'Researcher', 'Tools')
    await expect(page.locator('.ag-tab')).toContainText(
      `No tool here waits for your yes: Full auto’s judge looks first at what leaves the ordinary. On ${NAME}, run Native, its own check looks at its own tools. Only the Orchestrator’s own questions come to you on a card.`,
    )
    const agents = page.locator('.paged')
    await shot(page, `60d-agents-${theme}`)
    expect((await agents.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    // Models: the catalogue it reads, each provider's state, and what is known of a model.
    await rail(page, 'Models').click()
    await expect(
      page.getByRole('status').filter({ hasText: /^Sizes and prices: models\.dev, \d+ \w+ · \d+ services$/ }),
    ).toBeVisible()
    const frame = page.getByRole('region', { name: NAME, exact: true })
    const haiku = frame.getByRole('listitem').filter({ has: page.getByLabel('Tier of haiku') })
    await expect(haiku).toContainText('not installed')
    await expect(haiku.getByLabel('Tier of haiku')).toHaveValue('fast')
    await expect(haiku.getByRole('switch', { name: 'Agents may use haiku' })).toBeChecked()
    await haiku.getByRole('button', { name: 'haiku' }).click()
    await page.getByText('More: sizes, price, on or off, tier').click()
    await expect(page.locator('.mp-facts')).toContainText('Thinking levelsLow, Medium, High')
    await expect(page.locator('.mp-facts')).toContainText('Price if paid per token')
    await shot(page, `60d-models-${theme}`)
    expect(await faintModels(page)).toEqual([])
    await page.setViewportSize({ width: 1024, height: 900 })
    await shot(page, `60d-models-1024-${theme}`)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)).toBe(false)
    expect(await faintModels(page)).toEqual([])
  })
}
