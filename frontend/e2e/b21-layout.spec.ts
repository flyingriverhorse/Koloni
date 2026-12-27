import { expect, test } from './fixtures'
import { openFreshConversation } from './helpers'

// B-130 (live): on a narrow window the New role form and the column beside it were drawn into each other. It stands
// beside the roles' cells, and with no room for that under them; closed, New role has the focus again.
test('on a narrow window the New role form is under the cells, never over them', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 700 })
  await openFreshConversation(page)
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await page.getByRole('button', { name: 'New role', exact: true }).click()
  const cells = page.getByRole('region', { name: 'Roles', exact: true })
  const form = page.getByRole('complementary', { name: 'New role' })
  const boxes = async () => [(await cells.boundingBox())!, (await form.boundingBox())!]
  const [left, right] = await boxes()
  expect(right.x).toBeGreaterThanOrEqual(left.x + left.width)

  await page.setViewportSize({ width: 700, height: 700 })
  await expect
    .poll(async () => {
      const [over, under] = await boxes()
      return under.y - (over.y + over.height)
    })
    .toBeGreaterThanOrEqual(0)
  await page.getByRole('button', { name: 'Close the new role' }).click()
  await expect(form).toBeHidden()
  await expect(page.getByRole('button', { name: 'New role', exact: true })).toBeFocused()
  // opened again, the page is at the form
  await page.getByRole('button', { name: 'New role', exact: true }).click()
  await expect(form).toBeFocused()
  await expect(form.getByRole('heading', { name: 'New role' })).toBeInViewport()
})
