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

// (The user, 28 Dec 2026: a long message stood in a line or two of the box, whatever its length.)
test('the message box grows with what is written, wrapped lines too, and the last answer stays over it', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 480 })
  await openFreshConversation(page, {})
  const box = page.getByLabel('Message', { exact: true })
  await box.fill('look around, '.repeat(40)) // (more than the list shows)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('[data-run="completed"]')).toBeVisible({ timeout: 30_000 })
  const tall = () => box.evaluate(it => it.clientHeight)
  const under = () =>
    page.locator('.msg-list').evaluate(it => Math.round(it.scrollHeight - it.scrollTop - it.clientHeight))
  // (The list itself scrolls: one as tall as all it holds is always "at its end", and the chat opened at its top.)
  expect(await page.locator('.msg-list').evaluate(it => it.scrollHeight > it.clientHeight)).toBe(true)
  await expect.poll(under).toBeLessThan(2)
  const one = await tall()
  const said = 'Have someone else look at this before we call it done, at the files themselves. '
  await box.fill(said.repeat(3))
  await expect.poll(tall).toBeGreaterThan(one * 2)
  await expect.poll(under).toBeLessThan(2)
  await box.fill(said.repeat(60))
  await expect.poll(tall).toBeLessThanOrEqual(480 * 0.4)
  await expect.poll(under).toBeLessThan(2)
  await box.fill('')
  await expect.poll(tall).toBe(one)
})
