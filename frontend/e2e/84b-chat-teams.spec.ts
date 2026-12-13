import { expect, type Page, test } from './fixtures'
import { contrasts, openFreshConversation, shot } from './helpers'

// Slice 84b-1: "Teams for this chat", over the canvas's top right. In Manual the user picks a team and its recipe; the
// pick stays over a reload, and the Lead may then open only that team's roles - a Coder, which Docs has not, is
// refused, and the chat says why. Nothing leaves the machine: the fake model asks for the Coder.
const lowContrast = async (page: Page) =>
  (await page.locator('.chat-teams-panel').evaluate(contrasts)).filter(piece => piece.ratio < 4.5)
const window = (page: Page) => page.getByRole('dialog', { name: 'Teams for this chat' })
const open = (page: Page) => page.getByRole('button', { name: /^Teams for this chat/ }).click()

for (const theme of ['light', 'dark'] as const) {
  test(`Manual: a team and its recipe are kept, and a role outside it is refused (${theme})`, async ({ page }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    // (The Lead hands code on: asked to make the farewell, it asks for a Coder - not named by the user, who would let it in.)
    await openFreshConversation(page, { leadWrites: false })

    await page.getByRole('button', { name: 'Teams for this chat: No teams' }).click()
    await window(page)
      .getByRole('radio', { name: /Manual/ })
      .click()
    await expect(window(page)).toContainText('No team picked: the Orchestrator calls any role')
    await window(page).getByRole('button', { name: '+ Add a team with a recipe' }).click()
    await window(page).getByLabel('Team 1').selectOption({ label: 'Docs' })
    await expect(window(page).getByLabel('Recipe for Docs')).toBeVisible()
    await window(page).getByLabel('Recipe for Docs').selectOption({ label: 'Feature · 3–7 agents' }) // (each recipe says how many agents its run opens)
    await expect(page.getByRole('button', { name: 'Teams for this chat: 1 team, Manual' })).toBeVisible()
    await shot(page, `84b-teams-manual-${theme}`)
    expect(await lowContrast(page)).toEqual([])

    // Kept: read again from the server after a reload.
    await page.reload()
    await page.getByLabel('Message', { exact: true }).waitFor()
    await open(page)
    await expect(window(page).getByLabel('Team 1').locator('option:checked')).toHaveText('Docs')
    await expect(window(page).getByLabel('Recipe for Docs').locator('option:checked')).toHaveText(
      'Feature · 3–7 agents',
    )
    await page.keyboard.press('Escape')

    // The Lead asks for a Coder: Docs runs Feature (84b-2), which its lead runs (T1, one team in the chat too), so it is
    // refused and told to open the lead, which it then does; the chat says why: at the turn's end its steps fold, and
    // the first refusal's reason stays in sight under the fold's line (waited for once the turn is over).
    await page.getByLabel('Message', { exact: true }).fill('make farewell')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    await expect(chat.locator('details.turn-steps > summary')).toHaveText(/^Completed \d+ steps.*\d+ failed/, {
      timeout: 20_000,
    })
    const why = chat.locator('.turn-steps-why')
    await expect(why).toBeVisible()
    await expect(why).toContainText(/Coder is not yours to open: the Docs team's Feature recipe is run by its lead/)
    await expect(page.locator('.react-flow__node-agent').filter({ hasText: 'Coder' })).toHaveCount(0)
    await shot(page, `84b-teams-refused-${theme}`)

    // An agent's window stands in the same corner: the button goes to its left, both in sight.
    await page.locator('.react-flow__node-agent', { hasText: 'Orchestrator' }).locator('.node-title').first().click()
    await page.getByRole('complementary', { name: 'Inspector' }).getByRole('button', { name: 'Open window' }).click()
    const agentWindow = page.getByRole('region', { name: 'Agent window' })
    await expect(agentWindow).toBeVisible()
    const button = await page.getByRole('button', { name: /^Teams for this chat/ }).boundingBox()
    expect(button!.x + button!.width).toBeLessThanOrEqual((await agentWindow.boundingBox())!.x)
    await shot(page, `84b-teams-beside-agent-window-${theme}`)
  })
}
