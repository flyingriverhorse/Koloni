import { expect, test } from './fixtures'
import { OWN, openFreshConversation, rail, shot, usagePrice, usageTable } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

test.afterEach(async ({ request }) => {
  // The backend is shared: a price written here is not left for whatever runs after.
  await request.delete('/api/prices?model_id=fake-qwen', { headers: OWN })
})

test('a turn’s tokens are on the Usage page, its conversation opens from there, and a price you write becomes a cost', async ({
  page,
}) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  // One model step: the scripted model reports 120 tokens sent and 18 written for it.
  await page.getByLabel('Message', { exact: true }).fill('hello from the usage spec')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Hello! Ask me to read or change a file.')).toBeVisible()

  await rail(page, 'Usage').click()
  await expect(
    page.getByRole('group', { name: 'Projects' }).getByRole('button', { name: 'This project' }),
  ).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('group', { name: 'Period' }).getByRole('button', { name: 'Today' }).click()
  await shot(page, '21-usage')
  // Earlier specs' turns are in the same project: this turn is told by its conversation's row; a chat's cost is its
  // models', none yet.
  const talks = await usageTable(page, 'Chats')
  const row = talks.getByRole('row', { name: /hello from the usage spec/ })
  await expect(row.getByRole('cell')).toHaveText(['1', '1', '120', '18', '–'])
  await expect((await usageTable(page, 'Who started it')).getByRole('row', { name: /^You/ })).toBeVisible()
  const local = (await usageTable(page, 'Models')).getByRole('row', { name: /^fake-qwen · Local/ })
  await expect(local).toBeVisible()
  // No price was written: no money is shown, and the page says where one is written, once: by the Cost box.
  await expect(local.getByRole('cell').last()).toHaveText('–')
  await expect(page.getByRole('button', { name: 'Set prices' })).toHaveCount(1)
  await shot(page, '21-usage-table')

  // A price for the model the agents ran on is written on the same page, in the model's own reading.
  const price = await usagePrice(page, 'fake-qwen')
  await expect(price).toContainText('Tokens sent')
  await price.getByLabel('Sent', { exact: true }).fill('1000')
  await price.getByLabel('Written', { exact: true }).fill('2000')
  await price.getByLabel('Currency').fill('USD')
  await price.getByRole('button', { name: 'Save price' }).click()
  await expect(price.getByRole('button', { name: 'Remove' })).toBeVisible()
  await shot(page, '21-prices')

  // The usage is read again: the cost is there without leaving the page.
  // (The row adds up every spec's turns of today: one that was stopped mid-step makes it "at least".)
  await expect(local.getByRole('cell').last()).toHaveText(/^[≈≥] [\d,.]+ USD$/)
  await price.getByRole('button', { name: '‹ Summary' }).click()
  await price.getByRole('button', { name: 'How this is counted' }).click()
  await expect(price.getByText(/Cache reads and writes are counted at the cache prices you gave/)).toBeVisible()
  await shot(page, '21-usage-with-a-cost')

  // The row reads its conversation, which opens from there.
  await (await usageTable(page, 'Chats')).getByRole('button', { name: 'hello from the usage spec' }).click()
  await page.getByRole('button', { name: 'Open chat' }).click()
  await expect(
    page.getByRole('region', { name: 'Chat' }).getByText('Hello! Ask me to read or change a file.'),
  ).toBeVisible()
})

test('by keyboard alone: a jar, a day and a chat open their reading, "‹ Summary" gives the focus back, and the chat opens', async ({
  page,
}) => {
  // (A plan on the page only: no CLI runs. With reduced motion its honey stands at once.)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/providers', async route => {
    if (route.request().method() !== 'GET') return route.fallback()
    const real = await (await route.fetch()).json()
    const plan = {
      ...real[0],
      id: 'jar21',
      name: 'Jar plan',
      kind: 'codex_cli',
      base_url: null,
      step_down_at: 80,
      position: 90,
    }
    await route.fulfill({ json: [...real, plan] })
  })
  await page.route('**/api/providers/jar21/limits', route =>
    route.fulfill({
      json: {
        unknown: null,
        read_at: new Date().toISOString(),
        source: null,
        plan: 'pro',
        windows: [{ name: null, minutes: 10080, used_percent: 58, resets_at: null, stale: false }],
        credits: null,
      },
    }),
  )
  await openFreshConversation(page)
  await page.getByLabel('Message', { exact: true }).fill('hello from the usage keyboard')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(
    page.getByRole('region', { name: 'Chat' }).getByText('Hello! Ask me to read or change a file.'),
  ).toBeVisible()
  await rail(page, 'Usage').click()
  const reading = page.getByRole('region', { name: 'Reading' })
  const back = async () => {
    await expect(reading).toBeFocused()
    await page.keyboard.press('Tab')
    await expect(reading.getByRole('button', { name: '‹ Summary' })).toBeFocused()
    await page.keyboard.press('Enter')
  }

  const jar = page.getByRole('button', { name: /^Jar plan\. Week: 42% left/ })
  await expect(jar).toBeVisible()
  await page.getByRole('region', { name: 'What is left' }).getByRole('button', { name: 'Check now' }).focus()
  // (Other specs' plans may stand before it.)
  await expect(async () => {
    await page.keyboard.press('Tab')
    await expect(jar).toBeFocused({ timeout: 200 })
  }).toPass()
  await page.keyboard.press('Enter')
  await expect(reading.getByRole('meter', { name: 'Jar plan: Week left' })).toHaveAttribute('aria-valuenow', '42')
  await back()
  await expect(jar).toBeFocused()

  // The days are one stop: the last of them, today, first; the arrows go back in time.
  const days = page.getByRole('group', { name: 'Each day' }).getByRole('button')
  await expect(days).toHaveCount(30)
  await days.last().focus()
  await page.keyboard.press('ArrowLeft')
  await expect(days.nth(28)).toBeFocused()
  await page.keyboard.press('ArrowRight')
  await page.keyboard.press('Enter')
  await expect(reading).toContainText('Tokens sent')
  await back()
  await expect(days.last()).toBeFocused()

  await page.keyboard.press('Tab')
  await expect(page.getByRole('tab', { name: 'Chats' })).toBeFocused()
  // (Of more than five chats the table has every one.)
  await page.getByRole('button', { name: 'As a table' }).press('Enter')
  const row = page.getByRole('table').getByRole('button', { name: 'hello from the usage keyboard' })
  await row.focus()
  await page.keyboard.press('Enter')
  await expect(reading).toBeFocused()
  await reading.getByRole('button', { name: 'Open chat' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('hello from the usage keyboard')).toBeVisible()
})
