import { expect, test } from './fixtures'
import { openFreshConversation } from './helpers'

// B-130 (live): on a narrow window the New role form was drawn over the column beside the library - its own `flex: 1`
// left it 44px high in the page's column. (Its teams are gone, 0.2.1: the Orchestrator's strip stands there.)
test('on a narrow window the Orchestrator’s column and the New role form lie one under the other', async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 900 })
  await openFreshConversation(page)
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await page.getByRole('button', { name: 'New role' }).click()
  const [column, form] = [
    // (At this width its wrapper is no box of its own - "Roles ▸ N" sticks in the page's scroll.)
    await page.locator('.teams-board').boundingBox(),
    await page.locator('.role-panel').boundingBox(),
  ]
  expect(form!.y).toBeGreaterThanOrEqual(column!.y + column!.height - 1)
})

// 0.1.0-ui: on a small screen the roles are not up and down away - "Roles ▸ N" stays at the top while the page scrolls.
test('on a narrow window "Roles ▸ N" stays at the top of the page as it scrolls', async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 700 })
  await openFreshConversation(page)
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await page.getByRole('button', { name: 'New role' }).click() // (the form under the column: a page to scroll)
  const scroller = page.locator('.agents-page')
  // (Scrolled again till it goes: the page is tall enough only once the form is drawn.)
  await expect.poll(() => scroller.evaluate(one => (one.scrollTo(0, 800), one.scrollTop))).toBeGreaterThan(300)
  const [toggle, top] = [
    await page.getByRole('button', { name: /^Roles ▸/ }).boundingBox(),
    await scroller.boundingBox(),
  ]
  expect(Math.abs(toggle!.y - top!.y)).toBeLessThan(24)
})
