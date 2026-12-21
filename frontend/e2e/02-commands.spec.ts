import { expect, test, type Page } from './fixtures'
import { judgeOn, openFreshConversation } from './helpers'

async function ask(page: Page, text: string) {
  await page.getByLabel('Message', { exact: true }).fill(text)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
}

// 0.2.1: no command waits on a card. A line KOLONİ finds a fact on (`python check.py .env` names a file named like a
// secret; check.py reads no argument) is told to Full auto's judge with that fact - the stand-in judge finds it fine,
// so it runs, and its row says what KOLONİ saw. (Its risky end, refused and asked for again: 109-full-auto-judge.)
test('a command with a fact on it is told to the judge, runs, and shows its real output and exit code', async ({
  page,
  request,
}) => {
  await openFreshConversation(page)
  const back = await judgeOn(request)
  try {
    const chat = page.getByRole('region', { name: 'Chat' })
    await ask(page, 'run the tests')
    await expect(chat.getByText('The tests pass.')).toBeVisible({ timeout: 20_000 })
    await expect(chat.getByText('Run this command?')).toHaveCount(0)
    await expect(chat.getByText('exit 0')).toBeVisible()
    await expect(chat.locator('.tool-row-note')).toHaveText([
      'KOLONİ saw: it names a file named like a secret: [".env"]',
    ])
    // On the canvas the command is counted on its agent's node (the user's, 5 Nov); in the chat its output is the program's own.
    await expect(page.locator('.react-flow__node-agent')).toContainText('1 command')
    await chat.locator('.tool-row-head').filter({ hasText: 'python check.py' }).click()
    await expect(chat.locator('.tool-row-detail')).toContainText('2 passed')
  } finally {
    await back()
  }
})

test('a running command streams its output, survives a reload, and Stop kills it', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  // (0.2.1: it runs at once - its line names a secret file, a fact for the judge, which is off here)
  await ask(page, 'run the slow job')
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
