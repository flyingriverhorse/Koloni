// Slice 65: in a narrow window "Recent" (in the canvas's row since 0.2.3) and the turn's state in the top bar are both whole on the screen, and a long title is cut short.
import { expect, test, type Locator } from './fixtures'
import { openFreshConversation, turnDown, answerAsk } from './helpers'

const box = async (target: Locator) => (await target.boundingBox())!

// The chat of the test: a change a failure leaves waiting is turned down after it - it holds hello.py from the specs after.
let sent: string | null = null
test.afterEach(async ({ request }) => {
  if (sent) await turnDown(request, sent)
  sent = null
})

for (const [width, title] of [
  [700, null],
  [900, 'WWWW '.repeat(20).trim()],
] as const)
  test(`at ${width} px Recent and the state that waits are both on the screen, one line each${title ? ', with a long title' : ''}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 800 })
    sent = await openFreshConversation(page)
    // (The first message is the conversation's title.)
    // (0.2.1's k-yol-kartsiz: the fake Orchestrator asks before it changes .github/AGENTS.md; the turn waits for
    // you.)
    await page
      .getByLabel('Message', { exact: true })
      .fill(title ? `${title} flip the agents file` : 'flip the agents file, 65')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const state = page.locator('[data-run="waiting_approval"]')
    const turns = page.getByRole('button', { name: /^Recent/ })
    await expect(state).toBeVisible()
    // (0.2.4: this narrow the chat and the Canvas are a tab each)
    if (width <= 800) await page.getByRole('tab', { name: 'Canvas', exact: true }).click()
    await expect(turns).toBeVisible()
    // the title is cut short: what was too long for the line gave way
    if (title) {
      await expect
        .poll(() => page.locator('.chat-name-title').evaluate(el => el.scrollWidth > el.clientWidth))
        .toBe(true)
    }
    // (nothing takes a second line)
    expect((await box(page.locator('.topbar'))).height).toBe(40)
    expect((await box(page.locator('.open-chats'))).height).toBe(44)
    const [a, b] = [await box(turns), await box(state)]
    expect(a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y).toBe(true)
    // (and not apart by one of them being pushed off the window)
    for (const each of [a, b]) expect(each.x + each.width).toBeLessThanOrEqual(width)

    // (The file is left as it was.)
    if (width <= 800) {
      // what is picked on the Canvas is told over it, and over no other tab
      const inspector = page.locator('.inspector')
      await page.locator('.react-flow__node', { hasText: 'Orchestrator' }).first().click()
      await expect(inspector).toBeVisible()
      await page.getByRole('tab', { name: 'Chat', exact: true }).click()
      await expect(inspector).toBeHidden()
    }
    await answerAsk(page.getByRole('region', { name: 'Chat' }))
    await expect(page.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible()
  })
