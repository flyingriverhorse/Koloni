// B-174, B-180, B-195: with a turn that waits, Stop - or Resume while everything is held - and the bell in it, the top bar
// keeps to one line down to 1000 px, and the chat's name is seen on its tab under it.
import { expect, test } from './fixtures'
import { OWN, e2eProject, openFreshConversation, answerAsk } from './helpers'

for (const [width, held] of [
  [1283, false],
  [1210, false],
  [1171, false],
  [1000, false],
  [1147, true],
  [1000, true],
] as const) {
  test(`at ${width} px, with a turn at work${held ? ', held' : ''}, the top bar is one line and the chat’s name is seen`, async ({
    page,
  }) => {
    test.setTimeout(60_000)
    await page.setViewportSize({ width, height: 800 })
    await e2eProject(page)
    try {
      // (Your own messages still run while held.)
      if (held) expect((await page.request.post('/api/hold', { headers: OWN })).ok()).toBe(true)
      // The bell stands from the first note: a turn out of sight ends (the Board is answered here for it).
      let first: number | null = null
      await page.route('**/api/board', async route => {
        const real = await (await route.fetch()).json()
        first ??= Date.now()
        const status = Date.now() - first < 3000 ? 'running' : 'completed'
        const turn = {
          id: 'b174',
          status,
          started_at: 't',
          ended_at: null,
          agents: 1,
          provider_name: null,
          model_id: null,
          tokens: null,
          plan_waits: false,
        }
        const elsewhere = {
          conversation_id: 'out-of-sight',
          title: 'Elsewhere',
          agents: [],
          merges_pending: 0,
          turn,
          project_id: null,
        }
        await route.fulfill({ json: { ...real, conversations: [...real.conversations, elsewhere] } })
      })
      await openFreshConversation(page)
      // (The scripted Lead asks before it changes .github/AGENTS.md: its turn waits for the answer - 0.2.1's
      // k-yol-kartsiz, a file tool waits on no card.)
      const title = `Turn at work, bar ${width} px, flip the agents file slowly`
      await page.getByLabel('Message', { exact: true }).fill(title)
      await page.getByRole('button', { name: 'Send', exact: true }).click()
      const bar = page.locator('.topbar')
      await expect(bar.locator('[data-run="waiting_approval"]')).toBeVisible({ timeout: 15_000 })
      await expect(bar.getByRole('button', { name: /^Notifications/ })).toBeVisible({ timeout: 15_000 })
      await expect(bar.getByRole('button', { name: held ? 'Held · Resume' : 'Stop everything' })).toBeVisible()

      // one line: everything in it is as high up as Help, and the bar no higher than a bar of one line
      const help = (await bar.getByRole('button', { name: 'Help' }).boundingBox())!
      const tops = await bar
        .locator('button, button > :not(.bell-new)')
        .evaluateAll(all =>
          all
            .filter(el => el.getClientRects().length > 0)
            .map(el => [el.className, el.getBoundingClientRect().top + el.getBoundingClientRect().height / 2] as const),
        )
      for (const [name, middle] of tops)
        expect(Math.abs(middle - (help.y + help.height / 2)), String(name)).toBeLessThan(6)
      expect((await bar.boundingBox())!.height).toBe(40)
      // the title is there, cut short where it must be
      const shown = page.locator('.chat-name-title')
      await expect(shown).toHaveText(title)
      expect(await shown.evaluate(el => el.clientWidth)).toBeGreaterThanOrEqual(60)

      // (The file is left as it was - and let go before the next spec: 38e's `reject`.)
      await answerAsk(page.getByRole('region', { name: 'Chat' }))
      if (!held) await expect(page.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible({ timeout: 15_000 })
    } finally {
      // (A Board read still being answered as the test ends is let go, not a failure.)
      await page.unrouteAll({ behavior: 'ignoreErrors' })
      // (The backend is shared with the specs after this one: nothing is left held.)
      if (held) expect((await page.request.post('/api/hold/resume', { headers: OWN })).ok()).toBe(true)
    }
  })
}
