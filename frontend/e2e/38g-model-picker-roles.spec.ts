// The chat's model window says who runs on what (Q5, 0.1.12): the pick runs the Orchestrator, each agent its role's
// model - as text in the window, which fits at 320 px wide as at 1280.
import { expect, test } from './fixtures'
import { openFreshConversation, shot } from './helpers'

for (const width of [1280, 320])
  test(`the model window lists who runs on what, inside the window at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await openFreshConversation(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    await chat.getByRole('button', { name: /^Model:/ }).click()
    const panel = page.getByRole('form', { name: 'Model for this conversation' })
    const line = panel.getByText(/This model runs the Orchestrator\. Agents run on their roles’ models: \w+ → /)
    await expect(line).toBeVisible()
    // (Six named, the rest behind "+N more"; the Orchestrator itself is not among them.)
    await expect(line).not.toContainText('Orchestrator →')
    const box = (await panel.boundingBox())!
    expect(box.x).toBeGreaterThanOrEqual(0)
    expect(box.x + box.width).toBeLessThanOrEqual(width)
    expect(await line.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    await shot(panel, `model-picker-roles-${width}`)
    await page.keyboard.press('Escape')
  })
