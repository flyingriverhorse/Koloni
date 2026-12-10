// The chat's model window says who runs on what (Q5, 0.1.12): the pick runs the Orchestrator, each agent its role's
// model - as text in the window, which fits at 320 px wide as at 1280, the whole list opened too.
import { expect, test } from './fixtures'
import { openFreshConversation, shot } from './helpers'

for (const width of [1280, 320])
  test(`the model window lists who runs on what, inside the window at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await openFreshConversation(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    await chat.getByRole('button', { name: /^Model:/ }).click()
    const panel = page.getByRole('form', { name: 'Model for this conversation' })
    // (Whatever an earlier spec left on the roles: the agents' list, each "role → model".)
    const line = panel.getByText(/Agents run on their roles’ models: .+ → /)
    await expect(line).toBeVisible()
    await expect(line).not.toContainText('Orchestrator →') // (said first, not among the agents)
    const inside = async () => {
      const box = (await panel.boundingBox())!
      expect(box.x).toBeGreaterThanOrEqual(0)
      expect(box.y).toBeGreaterThanOrEqual(0)
      expect(box.x + box.width).toBeLessThanOrEqual(width)
      expect(await line.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    }
    await inside()
    await shot(panel, `model-picker-roles-${width}`)
    // The whole list opened: the window still inside the page, its button still reached.
    const more = line.getByRole('button', { name: /^\+\d+ more$/ })
    if (await more.count()) {
      await more.click()
      await expect(line.getByRole('button', { name: 'fewer' })).toHaveAttribute('aria-expanded', 'true')
      await inside()
      const use = panel.getByRole('button', { name: 'Use this model' })
      await use.scrollIntoViewIfNeeded()
      await expect(use).toBeInViewport()
    }
    await page.keyboard.press('Escape')
  })
