import { expect, test, type Page } from './fixtures'
import { openFreshConversation } from './helpers'

async function ask(page: Page, text: string) {
  await page.getByLabel('Message', { exact: true }).fill(text)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
}

test('the agent asks, waits through a reload, and goes on with the chosen answer', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await ask(page, 'which greeting do you want to use?')
  await expect(page.locator('[data-run="waiting_approval"]')).toBeVisible()
  // (0.1.5: the Orchestrator's question waits on its card over the message box.)
  const card = chat.getByRole('form', { name: 'Orchestrator asks' })
  await expect(card.getByText('Which greeting should I use?')).toBeVisible()
  await expect(page.locator('.react-flow__node-agent')).toContainText('Waits for your answer')

  // The question is a record: it is still there, still open, after a reload.
  await page.reload()
  await expect(card.getByRole('radio', { name: 'hey' })).toBeAttached()

  await card.getByRole('radio', { name: 'hey' }).check()
  await card.getByRole('button', { name: 'Submit' }).click()
  await expect(chat.getByText('Going with hey.')).toBeVisible()
  await expect(chat.getByLabel('Your answer', { exact: true })).toHaveCount(0)
  await expect(chat.getByText('Which greeting should I use?')).toBeVisible()
  await expect(page.getByText('DONE', { exact: true })).toBeVisible()
})

test('a question can be answered in your own words', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await ask(page, 'which greeting do you want to use?')
  const card = chat.getByRole('form', { name: 'Orchestrator asks' })
  await card.getByLabel('Your answer').fill('good morning')
  await card.getByRole('button', { name: 'Submit' }).click()
  await expect(chat.getByText('Going with good morning.')).toBeVisible()
})

test('a sub-agent’s question goes to the Orchestrator, which answers it: no card for you', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await ask(page, 'be careful with the greeting')
  await expect(chat.getByText('The reviewer found no problems.')).toBeVisible()
  // (k-soru, 0.2.1: only the Orchestrator's own question is a card)
  await expect(chat.getByRole('form', { name: /asks/ })).toHaveCount(0)
  await expect(chat.getByRole('button', { name: 'strict', exact: true })).toHaveCount(0)
  // The chat shows who asked what, not KOLONİ's note of it to the Orchestrator's model (its steps' folds opened).
  // (a turn may end and fold its steps at any moment: the folds are opened until the row is in sight)
  const asked = chat.locator('.said-plain', { hasText: /^Reviewer → Orchestrator( · answered)?: Strict or lenient\?/ })
  await expect(async () => {
    for (const fold of await chat.locator('details.turn-steps:not([open]) > summary').all()) await fold.click()
    await expect(asked.first()).toBeVisible({ timeout: 1000 })
  }).toPass()
  await expect(chat.getByText(/Answer with message_agent/)).toHaveCount(0)

  // The Orchestrator's answer went to the Reviewer: its report says so.
  await chat.getByRole('tab', { name: /Talk/ }).click()
  await expect(chat.getByText('Reviewed in strict mode.').first()).toBeVisible()
})
