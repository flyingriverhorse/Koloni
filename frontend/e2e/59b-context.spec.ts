import { expect, test } from './fixtures'
import { editRole, openFreshConversation, rail, openAgentFold, sayWindow } from './helpers'

test('a number the user says for a model that says none is used: past three quarters its older part is summarised, said with the summary to read, and the record is whole', async ({
  page,
  request,
}) => {
  await openFreshConversation(page)
  await sayWindow(request, null)

  // The fake model is no llama-server: its window is not found, and the user sets one.
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await editRole(page, 'Lead', 'tiers')
  const reads = page.getByRole('list', { name: 'How much each model reads, in tokens' })
  await reads.getByRole('button', { name: /^Not known, set how much/ }).click()
  await reads.getByLabel(/^At most this many tokens/).fill('1000')
  await page.keyboard.press('Enter')
  await expect(reads.getByRole('listitem')).toContainText('set by you')
  await expect(reads.getByRole('listitem')).toContainText('1,000')

  // Its second step sends 800 of 1000: before the third, the older part is summarised.
  await openFreshConversation(page)
  await page.getByLabel('Message', { exact: true }).fill('Fill the context.')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const chat = page.getByRole('region', { name: 'Chat' })
  await expect(chat.getByText('Summarised, and on.')).toBeVisible()

  await rail(page, 'Canvas').click()
  await page
    .locator('.react-flow__node-agent')
    .filter({ has: page.locator('.node-title', { hasText: /^Orchestrator/ }) })
    .last()
    .locator('.node-title')
    .click()
  await page.getByRole('complementary', { name: 'Inspector' }).getByRole('button', { name: 'Open window' }).click()
  const own = page.getByRole('region', { name: 'Agent window' })
  await openAgentFold(own, 'Details')
  await expect(own.locator('dt', { hasText: 'Context' }).locator('xpath=following-sibling::dd[1]')).toHaveText(
    /^12% · 120 in \/ \d+ out$/,
  ) // its last step: 120 of 1000
  await own.getByText('2 messages summarised for its model').click()
  await expect(own.getByText('SUMMARY: hello.py prints hi.')).toBeVisible()
  // The record is whole: both calls are in its steps.
  const steps = await openAgentFold(own, 'Every step as recorded')
  await expect(steps.getByText(/read_file/).first()).toBeVisible()
  await expect(steps.getByText(/list_dir/).first()).toBeVisible()

  // Put back, so that later runs start from the defaults.
  await sayWindow(request, null)
})
