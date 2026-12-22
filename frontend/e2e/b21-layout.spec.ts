import { expect, test } from './fixtures'
import { openFreshConversation } from './helpers'

// B-130 (live): on a narrow window the New role form and the column beside it were drawn into each other. The form lies
// over the roles' cards now, whole in the window and on top; the cards keep their place under it.
test('on a narrow window the New role form lies over the cards, whole, and they keep their place', async ({ page }) => {
  await page.setViewportSize({ width: 1000, height: 700 })
  await openFreshConversation(page)
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  const cards = page.locator('.agents-roles')
  await expect.poll(() => cards.evaluate(one => (one.scrollTo(0, 400), one.scrollTop))).toBe(400)
  // the filter stays at the top while they scroll
  const top = (await cards.boundingBox())!.y
  expect(Math.abs((await page.locator('.role-lib-top').boundingBox())!.y - top)).toBeLessThan(2)
  await page.getByRole('button', { name: 'New role' }).click()
  const form = page.locator('.role-panel')
  await expect(form).toBeInViewport({ ratio: 1 })
  expect(
    await form.evaluate(one => {
      const at = one.getBoundingClientRect()
      return one.contains(document.elementFromPoint(at.x + at.width / 2, at.y + at.height / 2))
    }),
  ).toBe(true)
  await page.getByRole('button', { name: 'Close the new role' }).click()
  expect(await cards.evaluate(one => one.scrollTop)).toBe(400)
  await expect(page.getByRole('button', { name: 'New role' })).toBeFocused()
})
