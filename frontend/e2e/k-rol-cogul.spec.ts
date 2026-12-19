import { expect, type Page, test } from './fixtures'
import { OWN, contrasts, openFreshConversation, settled, shot, setProject, putAppBack } from './helpers'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// K-rol-cogul, since 0.2.1 with no recipe: the Orchestrator splits the work in two, a Coder a part, in one reply - both open
// at once, two agents of one role under it on the canvas, as a tree (no frame, no step strip). Nothing leaves the machine:
// the fake model plays it.
const lowContrast = async (page: Page, selector: string) =>
  (await page.locator(selector).evaluate(contrasts)).filter(piece => piece.ratio < 4.5)

for (const theme of ['light', 'dark'] as const) {
  test(`the Orchestrator opens two Coders at once, both a box under it on the canvas (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    const id = await openFreshConversation(page, { leadWrites: false })
    await setProject(page, { spawn_approval: 'never' })
    const set = await request.patch(`/api/conversations/${id}`, {
      headers: OWN,
      data: { permission_mode: 'full_auto' },
    })
    expect(set.ok()).toBe(true)

    await page.getByLabel('Message', { exact: true }).fill(`split it in two, rc ${theme}`)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(page.getByRole('region', { name: 'Chat' }).getByText('Both parts are done.').last()).toBeVisible({
      timeout: 30_000,
    })
    const coders = page.locator('.react-flow__node-agent').filter({ hasText: /^Coder/ })
    await expect(coders).toHaveCount(2)
    await expect(page.locator('.team-frame, .team-steps')).toHaveCount(0)
    await settled(page)
    await shot(page, `k-rol-cogul-${theme}`)
    expect(await lowContrast(page, '.react-flow')).toEqual([])
  })
}
