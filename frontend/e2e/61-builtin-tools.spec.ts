import { expect, test } from './fixtures'
import { contrasts, openFreshConversation, OWN, rail, roleRow, say, shot } from './helpers'

// Slice 61: KOLONİ's own tools on the Tools page. One switched off reads so on a role's tile, the role keeps it, and
// the next turn's agent is not offered it (the fake model says which web tools it was given). Nothing leaves the machine.
test.use({ viewport: { width: 1440, height: 900 } })

test.afterEach(async ({ request }) => {
  // Put back as every other spec finds them: all on.
  for (const name of ['web_search', 'http_request', 'run_command'])
    expect((await request.put(`/api/builtin-tools/${name}`, { headers: OWN, data: { on: true } })).ok()).toBe(true)
})

for (const theme of ['light', 'dark'] as const)
  test(`a built-in tool switched off on the Tools page is offered to no agent (${theme})`, async ({ page }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    await say(page, 'which web tools, 61', 'Web tools: web_search, http_request.')

    await rail(page, 'Tools').click()
    await page.getByRole('tab', { name: /^KOLONİ’s tools/ }).click()
    const group = page.getByRole('region', { name: 'KOLONİ’s tools' })
    await expect(group.getByRole('switch', { name: 'Read attached files' })).toBeChecked()
    // Its switch is at its own row, in the list of its scene.
    await group.getByRole('tab', { name: /^Look things up/ }).click()
    const web = group.getByRole('tabpanel', { name: 'Look things up' }).getByRole('switch', { name: 'Search the web' })
    await expect(web).toBeChecked()
    await web.click()
    await expect(web).not.toBeChecked()
    await expect(group.getByRole('tab', { name: /^Look things up/ })).toContainText('3 tools · 1 off')
    // One that another goes with says so, and its own switch waits.
    const list = group.getByRole('tabpanel', { name: 'Look things up' })
    await list.getByRole('switch', { name: 'Web requests' }).click()
    await expect(list.getByRole('switch', { name: 'Read pages' })).toBeDisabled()
    await expect(list.getByText('off with Web requests')).toBeVisible()
    expect((await group.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await list.getByRole('switch', { name: 'Web requests' }).click()
    await expect(list.getByRole('switch', { name: 'Read pages' })).toBeChecked()
    // Every tool has a switch: what an agent needs most too.
    await group.getByRole('tab', { name: /^Run commands/ }).click()
    await group.getByRole('switch', { name: 'Run commands' }).click()
    await expect(group.getByRole('switch', { name: 'Run commands' })).not.toBeChecked()
    // In a narrow, low window the list is under all the scenes: it comes in sight.
    await page.setViewportSize({ width: 420, height: 800 })
    await group.getByRole('tab', { name: /^Files/ }).click()
    await expect(group.getByRole('heading', { name: 'Files' })).toBeInViewport()
    await group.getByRole('tab', { name: /^Look things up/ }).click()
    await page.setViewportSize({ width: 1440, height: 900 })
    await shot(group, `61-builtin-${theme}`)
    await shot(page, `61-tools-page-${theme}`)
    // The open scene and its list are on a ground of the scene's own colour: read on each.
    for (const name of [/^Files/, /^Run/, /^Look at/, /^Look things/, /^Work/]) {
      await group.getByRole('tab', { name }).click()
      expect((await group.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    }

    // With less motion asked for, a scene opened shows itself at once: nothing on the page moves.
    const moves = () => page.evaluate(() => document.getAnimations().filter(one => one instanceof CSSAnimation).length)
    await group.getByRole('tab', { name: /^Files/ }).click()
    expect(await moves()).toBeGreaterThan(0)
    await page.emulateMedia({ reducedMotion: 'reduce' })
    for (const name of [/^Files/, /^Run/, /^Look at/, /^Look things/, /^Work/]) {
      await group.getByRole('tab', { name }).click()
      expect(await moves()).toBe(0)
    }
    await page.emulateMedia({ reducedMotion: 'no-preference' })

    // The role editor: the Lead's role still lists it, and its tile says it is off on the Tools page.
    await group.getByRole('button', { name: 'on the Agents page' }).click()
    await roleRow(page, 'Lead').click()
    const panel = page.getByRole('complementary', { name: 'Role Orchestrator' })
    await panel.getByRole('tab', { name: 'Tools' }).click()
    const tile = panel.getByRole('button', { name: 'Search the web' })
    await expect(tile).toHaveAttribute('aria-pressed', 'true')
    await expect(tile).toContainText('off on the Tools page')
    // ... and so does the side of its cell.
    await panel.getByRole('tab', { name: 'Overview' }).click()
    await expect(panel.getByRole('button', { name: /^Use the web/ })).toContainText('1 off on the Tools page')
    await panel.getByRole('tab', { name: 'Tools' }).click()
    await expect(panel.getByRole('button', { name: 'Run commands' })).toContainText('off on the Tools page')
    await expect(panel.getByRole('button', { name: 'Web requests' })).not.toContainText('off on the Tools page')
    await shot(panel, `61-role-off-${theme}`)
    expect((await panel.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    // The next turn: the Lead is not offered it.
    await rail(page, 'Canvas').click()
    await say(page, 'which web tools now, 61', 'Web tools: http_request.')
  })
