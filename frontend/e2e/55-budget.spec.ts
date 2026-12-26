import { expect, test } from './fixtures'
import { OWN, openFreshConversation, appSettings, rail, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

const project = async (request: import('@playwright/test').APIRequestContext) =>
  (await (await request.get('/api/projects')).json())[0].id as string

test.afterEach(async ({ request }) => {
  // The backend is shared: a budget left here (all of KOLONİ's since 0.1.11) would hold back every spec's turn after this one.
  await request.patch('/api/settings', { headers: OWN, data: { monthly_budget: null } })
  await request.delete('/api/prices?model_id=fake-qwen', { headers: OWN })
  // Nor a turn left at work: it would hold hello.py from the specs after this one.
  const conversations: { id: string; title: string }[] = await (
    await request.get(`/api/projects/${await project(request)}/conversations`)
  ).json()
  for (const { id } of conversations.filter(c => c.title.startsWith('hello from the budget spec'))) {
    const { runs }: { runs: { id: string; status: string }[] } = await (
      await request.get(`/api/conversations/${id}`)
    ).json()
    for (const run of runs.filter(r => !['completed', 'failed', 'cancelled', 'interrupted'].includes(r.status)))
      await request.post(`/api/runs/${run.id}/cancel`, { headers: OWN })
  }
})

test('a monthly budget: set in Settings, a jar on Usage, beside the plans from 80%, which opens Usage, and over it a turn waits for your word', async ({
  page,
  request,
}) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  await page.getByLabel('Message', { exact: true }).fill('hello from the budget spec')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Hello! Ask me to read or change a file.')).toBeVisible()
  const price = { model_id: 'fake-qwen', input: 1000, output: 2000, currency: 'USD' }
  expect((await request.put('/api/prices', { headers: OWN, data: price })).ok()).toBe(true)
  // Earlier specs' turns of this month count too (the budget is all of KOLONİ's): it is set from what is spent.
  const { spent } = await (await request.get('/api/budget')).json()
  expect(spent).toBeGreaterThan(0)

  const settings = await appSettings(page, 'Limits and money')
  await settings.getByLabel('Monthly budget').fill((spent / 0.85).toFixed(6))
  await settings.getByRole('button', { name: 'Save' }).click()
  const pill = page
    .getByRole('banner')
    .getByRole('button', { name: /^Left on your plans: .*Budget \d+% (left|over) this month$/ })
  await expect(pill).toHaveAccessibleName(/Budget 1\d% left this month$/)
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Settings' }).click()

  await pill.click()
  const left = page.getByRole('dialog', { name: 'What is left' })
  await expect(left).toContainText(/KOLONİ has (at most )?1\d% of its monthly budget left\./)
  await left.getByRole('button', { name: 'Open the budget' }).click()
  // (all of KOLONİ's: it opens Usage on All projects - never shown as one project's share)
  await expect(
    page.getByRole('group', { name: 'Projects' }).getByRole('button', { name: 'All projects', pressed: true }),
  ).toBeVisible()
  await page.getByRole('button', { name: /^Monthly budget\. .* USD left\. Near its limit/ }).click()
  const section = page.getByRole('region', { name: 'Reading' })
  await expect(section.getByRole('meter', { name: 'Monthly budget left' })).toBeVisible()
  await expect(section.getByText(/ USD left this month$/)).toBeVisible()
  // Read here, set in Settings › Limits and money.
  await section.getByRole('button', { name: 'Change in Settings' }).click()
  await expect(settings.getByLabel('Monthly budget')).toBeVisible()
  await rail(page, 'Usage').click()
  await shot(page, '55-usage-budget')

  // Over it: the message waits for the user's word, and goes on with it.
  expect((await request.patch('/api/settings', { headers: OWN, data: { monthly_budget: spent / 2 } })).ok()).toBe(true)
  await rail(page, 'Canvas').click()
  await expect(pill).toHaveAccessibleName(/Budget \d+% over this month$/, { timeout: 10_000 })
  await pill.click()
  await expect(left).toContainText('a new message asks before its work starts')
  await page.keyboard.press('Escape')
  await page.getByLabel('Message', { exact: true }).fill('one more over the budget')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const card = chat.getByRole('group', { name: 'Over this month’s budget' })
  await expect(card).toContainText('Send it anyway?')
  await shot(page, '55-over-budget')
  await card.getByRole('button', { name: 'Go on anyway' }).click()
  await expect(card).toHaveCount(0)
  // (.first(): on a CI runner the words showed twice at this moment - the message and a second place.)
  await expect(chat.getByText('one more over the budget').first()).toBeVisible()
  await expect(page.getByLabel('Message', { exact: true })).toHaveValue('')
})
