import { expect, test, type Page } from './fixtures'
import { addRole, dropRole, openFreshConversation, openAgentFold, windowFromPanel } from './helpers'

async function ask(page: Page, text: string) {
  await page.getByLabel('Message', { exact: true }).fill(text)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
}

test('the lead hands a review to a Reviewer and its report comes back', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await ask(page, 'review the greeting')
  await expect(chat.getByText('The reviewer found no problems.')).toBeVisible()

  // The chat is the lead's conversation: one row for the sub-agent, not its transcript.
  const row = chat.getByRole('button', { name: /Reviewer.*Review hello\.py/ })
  await expect(row).toContainText('done')
  await expect(chat.getByText('Looks fine.')).toHaveCount(0)

  // Two agents on the canvas, each one small node: what the Reviewer did is counted on it (the user's, 5 Nov).
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(2)
  await expect(page.locator('.react-flow__node-agent').nth(1)).toContainText('1 tool')
  await row.click()
  const inspector = page.getByRole('complementary', { name: 'Inspector' })
  await expect(inspector.getByText('Review hello.py')).toBeVisible()
  // K-inspector: its report on its card; in its window its raw steps, the last of which does not say it again.
  await expect(inspector.locator('.agent-report').getByText('Looks fine.')).toBeVisible()
  const own = await windowFromPanel(page)
  const steps = await openAgentFold(own, 'Every step as recorded')
  await expect(steps.getByText('Looks fine.')).toHaveCount(0)
  await expect(steps.getByText('read_file hello.py')).toBeVisible()
  await own.getByRole('button', { name: 'Close agent window' }).click()

  await chat.getByRole('tab', { name: /Talk/ }).click()
  await expect(chat.getByText('Orchestrator → Reviewer · task')).toBeVisible()
  await expect(chat.getByText('Reviewer → Orchestrator · report')).toBeVisible()
  await expect(chat.getByText('Looks fine.')).toBeVisible()

  // Reloading shows the same tree and channel from the stored records.
  await page.reload()
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(2)
  await page.getByRole('region', { name: 'Chat' }).getByRole('tab', { name: /Talk/ }).click()
  await expect(page.getByText('Reviewer → Orchestrator · report')).toBeVisible()
})

test.afterEach(({ request }) => dropRole(request, 'Planner'))

test('a role a sub-agent asks for is made at once, for its chat alone', async ({ page, request }) => {
  await addRole(request, 'Planner', 'plan', ['read_file', 'create_role'])
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  // Defaults: the user's own Planner opens without asking, then makes a role - at once at Full auto (its "Create
  // this role?" card went with Auto-edit files, 0.2.1).
  await ask(page, 'plan the docs')
  await expect(chat.getByText('The plan is ready.')).toBeVisible()
  await expect(chat.getByText('Create this role?')).toHaveCount(0)

  await chat.getByText('Made a role for this chat: Documenter').click()
  await expect(chat.getByText('Writes the docs.')).toBeVisible()

  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await expect(page.getByRole('button', { name: /^Planner/ })).toBeVisible()
  await expect(page.getByRole('button', { name: /^Documenter/ })).toHaveCount(0)
})
