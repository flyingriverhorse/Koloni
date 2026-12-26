import { expect, test } from './fixtures'
import { openFreshConversation, appSettings, putAppBack, saveSettings } from './helpers'

// (The app's since 0.1.11: what a test sets would reach every spec after it.)
test.afterEach(async ({ request }) => putAppBack(request))

test('two sub-agents opened in one step work at the same time', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await page.getByLabel('Message', { exact: true }).fill('have both files reviewed')
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  // Both are at work at once: the top bar counts them, and the chat has a row for each.
  await expect(page.locator('.topbar').getByRole('button', { name: /^2 agents at work/ })).toBeVisible()
  await expect(chat.getByRole('button', { name: /Reviewer 2.*Review check\.py slowly/ })).toContainText('working')
  await expect(chat.getByRole('button', { name: /Reviewer Review hello\.py slowly/ })).toContainText('working')
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(3)

  await expect(chat.getByText('Both reviewers are done.')).toBeVisible({ timeout: 15_000 })
  await expect(chat.getByRole('button', { name: /Reviewer 2.*Review check\.py slowly/ })).toContainText('done')
  await expect(page.locator('[data-run="completed"]')).toBeVisible()
})

test('with one agent at a time the second waits for a free slot', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  // (Every chat follows it: Settings › Limits and money - the app's since 0.1.11.)
  const settings = await appSettings(page, 'Limits and money')
  // (Under More limits since 0.1.10, closed until opened.)
  await settings.getByText(/^More limits/).click()
  await settings.getByLabel('Agents at the same time').fill('1')
  await saveSettings(page, 'Limits and money')

  await page.getByLabel('Message', { exact: true }).fill('have both files reviewed')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByRole('button', { name: /Reviewer 2.*Review check\.py slowly/ })).toContainText(
    'waiting for a slot',
  )
  await expect(page.getByText('Waiting for a slot', { exact: true })).toBeVisible()
  await expect(chat.getByText('Both reviewers are done.')).toBeVisible({ timeout: 20_000 })
})
