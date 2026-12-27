import type { Page } from '@playwright/test'
import { expect, test } from './fixtures'
import { openFreshConversation, repoProject, shot } from './helpers'

/** What of the top bar and the chat reaches past what is seen of it: past the window, or under the stage's edge. */
const cut = (page: Page) =>
  page.evaluate(() => {
    const window = document.documentElement.clientWidth
    const stage = document.querySelector('.stage')!.getBoundingClientRect().right
    const past = (of: string, edge: number) =>
      [...document.querySelectorAll<HTMLElement>(of)]
        .filter(part => part.getBoundingClientRect().right > edge + 0.5 && !part.closest('.chat-edge'))
        .map(part => `${part.tagName}.${part.className} ${part.getBoundingClientRect().right} > ${edge}`)
    return [...past('.topbar *', window), ...past('.chat, .chat *', stage)]
  })

// K31, K47: the chat kept 340 px where a phone's width less the bars at its sides leaves it less, and was cut there.
test('a window made as narrow as a phone cuts nothing of the chat or the top bar', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 })
  // (A git project: its branch and how many files changed are in the canvas's row too.)
  await openFreshConversation(page, { root: repoProject('dar') })
  await page.getByLabel('Message', { exact: true }).fill(`look at src/some/deep/folder/${'long_name_'.repeat(6)}.py`)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('[data-run="completed"]')).toBeVisible({ timeout: 30_000 })
  for (const width of [420, 390, 360]) {
    await page.setViewportSize({ width: 1600, height: 900 })
    await page.setViewportSize({ width, height: 800 })
    await expect.poll(() => cut(page), { message: `at ${width} px` }).toEqual([])
    await shot(page, `narrow-${width}`)
  }
})
