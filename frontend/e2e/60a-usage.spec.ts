import { expect, type APIRequestContext, test } from './fixtures'
import { contrasts, OWN, openFreshConversation, rail, shot, usagePrice, usageTable } from './helpers'
import { FAKE_CLAUDE } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

const NAME = 'Usage Claude'

// The backend is shared: the budget, price and provider made here are not left for whatever runs after.
async function putBack(request: APIRequestContext) {
  await request.patch('/api/settings', { headers: OWN, data: { monthly_budget: null } })
  await request.delete('/api/prices?model_id=fake-qwen', { headers: OWN })
  for (const provider of await (await request.get('/api/providers')).json())
    if (provider.name === NAME) await request.delete(`/api/providers/${provider.id}`, { headers: OWN })
}

test.afterEach(async ({ request }) => {
  await putBack(request)
})

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme the Usage page reads at a glance: what is left on a shelf, one reading beside it, every text of both readable`, async ({
    page,
    request,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    await page.getByLabel('Message', { exact: true }).fill(`hello from the ${theme} usage page`)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(
      page.getByRole('region', { name: 'Chat' }).getByText('Hello! Ask me to read or change a file.'),
    ).toBeVisible()
    // A price, and a budget twice what is spent: the month's jar is half full.
    expect(
      (
        await request.put('/api/prices', {
          headers: OWN,
          data: { model_id: 'fake-qwen', input: 1000, output: 2000, currency: 'USD' },
        })
      ).ok(),
    ).toBe(true)
    // (KOLONİ's budget, all of its chats: 0.1.11)
    const { spent } = await (await request.get('/api/budget')).json()
    expect((await request.patch('/api/settings', { headers: OWN, data: { monthly_budget: spent * 2 } })).ok()).toBe(
      true,
    )
    // A Claude Code whose last run said 42% of its five hours: its reading is answered here, no CLI is run.
    const made = await request.post('/api/providers', {
      headers: OWN,
      data: { name: NAME, kind: 'claude_cli', executable: FAKE_CLAUDE },
    })
    expect(made.ok()).toBe(true)
    const { id } = await made.json()
    const resets = new Date(Date.now() + 3600_000).toISOString()
    await page.route(`**/api/providers/${id}/limits`, route =>
      route.fulfill({
        json: {
          unknown: null,
          read_at: new Date().toISOString(),
          source: 'its last run',
          plan: null,
          windows: [{ name: 'five_hour', minutes: 300, used_percent: 42, resets_at: resets, stale: false }],
          credits: null,
        },
      }),
    )
    await page.reload()

    await rail(page, 'Usage').click()
    await page.getByRole('group', { name: 'Period' }).getByRole('button', { name: 'Today' }).click()
    // The numbers in the reading: the usage's four, then what the day alone knows (Today, this project).
    const numbers = page.locator('.usage-facts > div')
    await expect(numbers.locator('dt')).toHaveText([
      'Answers',
      'Tokens sent',
      'Tokens written',
      'Cost',
      'Failed',
      'Files changed',
    ])
    await expect(numbers.filter({ hasText: 'Cost' }).locator('dd').first()).toHaveText(/^[≈≥] [\d,.]+ USD$/)
    // On the shelf what is left of the plan and, with All projects, of all of KOLONİ's budget (0.1.11), side by side; the
    // reading beside the shelf.
    await page.getByRole('group', { name: 'Projects' }).getByRole('button', { name: 'All projects' }).click()
    const shelf = page.getByRole('region', { name: 'What is left' })
    const reading = page.getByRole('region', { name: 'Reading' })
    const plan = shelf.getByRole('button', { name: new RegExp(`^${NAME}\\. 5 hours: 58% left\\. 5 hours: refills `) })
    const budget = shelf.getByRole('button', { name: /^Monthly budget\. .+ USD left/ })
    await expect(plan).toBeVisible()
    await expect(budget).toBeVisible()
    // (Its numbers on paper: the shelf of skills on Tools has jars and labels too.)
    expect((await plan.locator('.jar-tag').first().boundingBox())!.width).toBeGreaterThan(40)
    expect((await plan.boundingBox())!.y).toBe((await budget.boundingBox())!.y)
    const box = async (of: typeof shelf) => (await of.boundingBox())!
    expect((await box(shelf)).x + (await box(shelf)).width).toBeLessThan((await box(reading)).x)
    await page.mouse.move(0, 0)
    await shot(page, `60a-usage-${theme}`)

    // Every text of the page, and of each reading, stands out from what it is on.
    const reads = async (least: number) => {
      await page
        .locator('.usage-page details')
        .evaluateAll(folds => folds.forEach(fold => ((fold as HTMLDetailsElement).open = true)))
      await page
        .locator('.usage-page .hint-bubble')
        .evaluateAll(hints => hints.forEach(hint => ((hint as HTMLElement).hidden = false)))
      const pieces = await page.locator('.usage-page').evaluate(contrasts)
      expect(pieces.length).toBeGreaterThanOrEqual(least)
      expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
      await page
        .locator('.usage-page .hint-bubble')
        .evaluateAll(hints => hints.forEach(hint => ((hint as HTMLElement).hidden = true)))
    }
    await reads(30)
    for (const open of [
      plan,
      budget,
      page.getByRole('group', { name: 'Each day' }).getByRole('button').last(),
      page.getByRole('region', { name: 'Where it went' }).getByRole('listitem').first().getByRole('button'),
    ]) {
      await open.click()
      await expect(reading.getByRole('button', { name: '‹ Summary' })).toBeVisible()
      await reads(25)
    }
    await usageTable(page, 'Models')
    await reading.getByRole('button', { name: '‹ Summary' }).click()
    await usagePrice(page, 'fake-qwen')
    await reads(40)

    // In a narrow window the reading is under the shelf, and nothing scrolls sideways, on a phone either.
    for (const width of [700, 390]) {
      await page.setViewportSize({ width, height: 844 })
      expect((await box(reading)).y).toBeGreaterThan((await box(shelf)).y)
      expect(await page.locator('.usage-page').evaluate(p => p.scrollWidth <= p.clientWidth)).toBe(true)
      // (The buttons are clipped by their group: the last of them has to be in it whole.)
      expect(
        await page.locator('.usage-seg').evaluateAll(all => all.every(seg => seg.scrollWidth <= seg.clientWidth)),
      ).toBe(true)
    }
    await shot(page, `60a-usage-phone-${theme}`)
  })
