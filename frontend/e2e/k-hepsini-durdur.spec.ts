import { expect, test } from './fixtures'
import { OWN, openFreshConversation, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// The backend is shared with the specs after this one: whatever happens here, nothing is left held.
test.afterEach(async ({ page }) => {
  expect((await page.request.post('/api/hold/resume', { headers: OWN })).ok()).toBe(true)
})

for (const theme of ['light', 'dark'] as const) {
  test(`Stop everything, ${theme}: it asks, stops the turn, lists it, the bar says Held, and Resume lets go`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    // (Ends in "slowly": the scripted Lead runs slow.py, 30 s - 0.2.1: it waits on no card -, and its turn is at work.)
    const title = `hold ${theme} ${Date.now()} run it slowly`
    const chat = page.getByRole('region', { name: 'Chat' })
    await openFreshConversation(page)
    await page.getByLabel('Message', { exact: true }).fill(title)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(chat.locator('.tool-row-detail')).toContainText('tick 1', { timeout: 15_000 })

    const bar = page.locator('.topbar')
    await bar.getByRole('button', { name: 'Stop everything' }).click()
    const ask = page.getByRole('dialog', { name: 'Stop everything' })
    await expect(ask).toContainText(/answers? running in your chats will stop/)
    await expect(ask).toContainText('Your own messages still run')
    await shot(page, `hold-confirm-${theme}`)
    await ask.getByRole('button', { name: 'Stop everything' }).click()

    const held = page.getByRole('dialog', { name: 'Everything is held' })
    await expect(held.getByRole('region', { name: 'Stopped' }).getByRole('button', { name: title })).toBeVisible()
    await expect(held.getByRole('region', { name: 'Held' })).toContainText('A report that would wake an answer')
    await expect(held).toContainText(/Resume: \d+ stopped answers? stays? stopped - send a message to go on\./)
    await expect(chat.getByText('killed')).toBeVisible()
    await shot(page, `hold-stopped-${theme}`)
    await page.keyboard.press('Escape')
    await expect(held).toHaveCount(0)
    const resume = bar.getByRole('button', { name: 'Held · Resume' })
    await expect(resume).toBeVisible()
    await shot(bar, `hold-bar-${theme}`)

    await resume.click()
    await held.getByRole('button', { name: 'Resume' }).click()
    // (Nothing is held: Stop everything is on the bar while another chat runs, else in the state's panel.)
    await expect(resume).toHaveCount(0)
    const stop = bar.getByRole('button', { name: 'Stop everything' })
    if (!(await stop.isVisible())) await bar.locator('.now').click()
    await expect(page.getByRole('button', { name: 'Stop everything' })).toBeVisible()
    expect((await (await page.request.get('/api/hold')).json()).held).toBe(false)
  })

  test(`a chat out of sight failing twice: the bell counts both and lists both, ${theme}`, async ({ page }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    // No scripted model turn fails: the Board is answered here, with a chat out of sight whose two turns fail.
    const steps = ['running', 'failed', 'running', 'failed'] as const
    let first: number | null = null
    await page.route('**/api/board', async route => {
      // (By time, not by request: the page reads the Board more than once as it opens; it then reads it every 5 s.)
      first ??= Date.now()
      const at = Math.min(Math.floor((Date.now() - first) / 4000), steps.length - 1)
      const turn = {
        id: `t${at >> 1}`,
        status: steps[at],
        started_at: null,
        ended_at: null,
        agents: 0,
        provider_name: null,
        model_id: null,
        tokens: null,
        plan_waits: false,
      }
      const chat = {
        conversation_id: 'out-of-sight',
        title: 'Nightly look',
        agents: [],
        merges_pending: 0,
        turn,
        project_id: null,
      }
      await route.fulfill({
        json: { backlog_waiting: 0, limit: null, running: 0, conversations: [chat], conflicts: [] },
      })
    })
    await openFreshConversation(page)
    const bell = page.locator('.topbar').getByRole('button', { name: /^Notifications/ })
    await expect(bell).toHaveAccessibleName('Notifications, 2 new', { timeout: 30_000 })
    // (Nothing pops up: the bell is the only place.)
    await expect(page.locator('.toast')).toHaveCount(0)
    await shot(page, `bell-two-new-${theme}`)
    await bell.click()
    const list = page.getByRole('dialog', { name: 'Recent notifications' })
    await expect(list.getByRole('listitem').filter({ hasText: 'Failed · Nightly look' })).toHaveCount(2)
    await expect(list.getByRole('listitem')).toHaveCount(2)
    await expect(bell).toHaveAccessibleName('Notifications')
    await shot(page, `bell-recent-${theme}`)
  })
}
