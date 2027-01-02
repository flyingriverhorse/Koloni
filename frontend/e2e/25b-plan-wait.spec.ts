import { readFileSync, writeFileSync } from 'node:fs'
import { expect, test } from './fixtures'
import { OWN, messageBox, openFreshConversation, shot } from './helpers'
import { CLAUDE_PLAN, FAKE_CLAUDE } from './paths.mjs'

const NAME = 'Claude Code'
const RESETS = Math.floor(Date.now() / 1000) + 2 * 3600
// As Claude Code says it (tests/test_limits.py REJECTED).
const FULL = {
  type: 'rate_limit_event',
  rate_limit_info: {
    status: 'rejected',
    rateLimitType: 'five_hour',
    utilization: 1,
    resetsAt: RESETS,
    unifiedWindows: { five_hour: { utilization: 1, resetsAt: RESETS } },
  },
}
const usage = (utilization: number) => ({
  rate_limits_available: true,
  rate_limits: { five_hour: { utilization, resets_at: new Date(RESETS * 1000).toISOString() } },
})

test('work a full plan cut short: its time, Cancel, and Go on', async ({ page, request }) => {
  const was = readFileSync(CLAUDE_PLAN, 'utf8')
  const plan = (more: object) => writeFileSync(CLAUDE_PLAN, JSON.stringify({ ...JSON.parse(was), ...more }))
  const made = await request.post('/api/providers', {
    headers: OWN,
    data: { name: NAME, kind: 'claude_cli', mode: 'native', executable: FAKE_CLAUDE },
  })
  const { id } = await made.json()
  const other = await request.post('/api/providers', {
    headers: OWN,
    data: {
      name: 'Copilot',
      kind: 'copilot_cli',
      executable: 'no-such-copilot',
      models: [
        { name: 'astra', tier: 'strongest' },
        { name: 'luna', tier: 'fast' },
      ],
    },
  })
  try {
    plan({
      usage: usage(100),
      script: [{ say: 'I read the letters.' }, { emit: FULL }, { fail: 'You have hit your limit' }],
    })
    const chat = await openFreshConversation(page)
    await request.patch(`/api/conversations/${chat}`, { headers: OWN, data: { provider_id: id } })
    await messageBox(page).fill('Answer the letters')
    await messageBox(page).press('Enter')
    const card = page.getByRole('status').filter({ hasText: 'limit is reached' })
    await expect(card).toContainText(/Claude Code's limit is reached\. It goes on (at|on) .+\. Cancel/, {
      timeout: 20_000,
    })
    await expect(card.getByRole('button', { name: 'Go on with astra' })).toBeVisible()
    for (const dark of [false, true])
      for (const width of [1280, 375]) {
        await page.setViewportSize({ width, height: 800 })
        await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
        await card.scrollIntoViewIfNeeded()
        await shot(page, `25b-wait-${dark ? 'dark' : 'light'}-${width}`)
        // (pressed with a finger as its neighbour is)
        const tall = async (name: string) =>
          (await card.getByRole('button', { name, exact: true }).boundingBox())!.height
        expect(await tall('Cancel')).toBe(await tall('Go on with astra'))
      }
    await page.evaluate(() => document.documentElement.classList.remove('dark'))
    await page.setViewportSize({ width: 1280, height: 800 })
    await card.getByText('More models').click()
    await shot(card, '25b-more')
    await page.getByRole('button', { name: 'Cancel', exact: true }).click()
    await expect(page.getByText(/It goes on (at|on)/)).toHaveCount(0)
    // Still full: a press waits for it again.
    const press = page.getByRole('button', { name: 'Go on', exact: true })
    await shot(page, '25b-cancelled')
    await press.click()
    await expect(card).toContainText('It goes on')
    await page.getByRole('button', { name: 'Cancel', exact: true }).click()
    // It has room again: the press starts the answer, which says why over it.
    plan({ usage: usage(3), script: [{ say: 'The letters are answered.' }] })
    await request.post(`/api/providers/${id}/limits/check`, { headers: OWN })
    await press.click()
    await expect(page.getByText('The letters are answered.')).toBeVisible({ timeout: 20_000 })
    await expect(page.getByText(/^You went on/)).toBeVisible()
    await shot(page, '25b-went-on')
  } finally {
    writeFileSync(CLAUDE_PLAN, was)
    for (const one of [id, (await other.json()).id]) await request.delete(`/api/providers/${one}`, { headers: OWN })
  }
})
