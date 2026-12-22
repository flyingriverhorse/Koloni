import { expect, test } from './fixtures'
import { openFreshConversation } from './helpers'

// B-130 (live): on a narrow window the New role form and the column beside it were drawn into each other. It stands
// beside the roles' cards now, and with no room for that in their place; they are where they were as it is closed.
test('on a narrow window the New role form is beside the cards, then in their place, and they keep theirs', async ({
  page,
}) => {
  await page.setViewportSize({ width: 900, height: 700 })
  await openFreshConversation(page)
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await page.getByRole('button', { name: 'New role' }).click()
  const cards = page.locator('.agents-roles')
  const form = page.locator('.role-panel')
  const [left, right] = [(await cards.boundingBox())!, (await form.boundingBox())!]
  expect(right.x).toBeGreaterThanOrEqual(left.x + left.width)
  await page.getByRole('button', { name: 'Close the new role' }).click()

  await page.setViewportSize({ width: 700, height: 700 })
  await expect.poll(() => cards.evaluate(one => (one.scrollTo(0, 400), one.scrollTop))).toBe(400)
  // the filter stays at the top while they scroll
  const top = (await cards.boundingBox())!.y
  expect(Math.abs((await page.locator('.role-lib-top').boundingBox())!.y - top)).toBeLessThan(2)
  await page.getByRole('button', { name: 'New role' }).click()
  await expect(form).toBeInViewport({ ratio: 1 })
  await expect(page.getByRole('searchbox', { name: 'Search roles' })).toBeHidden()
  await page.getByRole('button', { name: 'Close the new role' }).click()
  await expect(page.getByRole('searchbox', { name: 'Search roles' })).toBeVisible()
  expect(await cards.evaluate(one => one.scrollTop)).toBe(400)
  await expect(page.getByRole('button', { name: 'New role' })).toBeFocused()
})
