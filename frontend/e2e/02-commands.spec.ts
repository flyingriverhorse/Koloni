import { expect, test, type Page } from './fixtures'
import { openFreshConversation } from './helpers'

async function ask(page: Page, text: string) {
  await page.getByLabel('Message', { exact: true }).fill(text)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
}

test('a command is asked for, runs once, and shows its real output and exit code', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await ask(page, 'run the tests')
  await expect(page.locator('[data-run="waiting_approval"]')).toBeVisible()
  await expect(chat.getByText('Run this command?')).toBeVisible()
  await expect(chat.getByText('This machine', { exact: true })).toBeVisible()

  await chat.getByRole('button', { name: 'Run once' }).click()
  await expect(chat.getByText('The tests pass.')).toBeVisible()
  await expect(chat.getByText('exit 0')).toBeVisible()
  // On the canvas the command is counted on its agent's node (the user's, 5 Nov); in the chat its output is the program's own.
  await expect(page.locator('.react-flow__node-agent')).toContainText('1 command')
  await chat.locator('.tool-row-head').filter({ hasText: 'python check.py' }).click()
  await expect(chat.locator('.tool-row-detail')).toContainText('2 passed')
})

test('a running command streams its output, survives a reload, and Stop kills it', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await ask(page, 'run the slow job')
  await chat.getByRole('button', { name: 'Run once' }).click()
  // (In the chat a command opens by itself as its output comes: 0.1.5.)
  const row = chat.locator('.tool-row-head').filter({ hasText: 'python -u slow.py' })
  const output = chat.locator('.tool-row-detail')
  await expect(output).toContainText('tick 2')
  await expect(row).toHaveAttribute('aria-expanded', 'true')

  // A reload rebuilds the live output from the server and it keeps arriving.
  await page.reload()
  await expect(output).toContainText('tick 2')
  const before = ((await output.textContent()) ?? '').length
  await expect.poll(async () => ((await output.textContent()) ?? '').length).toBeGreaterThan(before)

  await page.getByRole('button', { name: 'Stop', exact: true }).click()
  await expect(chat.getByText('killed')).toBeVisible()
  await expect(page.getByText('STOPPED', { exact: true })).toBeVisible()
  // (Stopped is not a failure: it closes, as a command that ended well does.)
  await expect(row).toHaveAttribute('aria-expanded', 'false')
  await row.click()
  // Stopped means stopped: no more output arrives.
  const stopped = ((await output.textContent()) ?? '').length
  await page.waitForTimeout(1500)
  expect(((await output.textContent()) ?? '').length).toBe(stopped)
})
