// Full access (0.2.1, k-tam-erisim) in the browser: picked in the chat's level menu, its one-time confirm said yes to,
// the mark on the button, the chat's row and its folder's tab; then a line Full auto's judge would be asked about (it
// names a file named like a secret) runs with no judge, its row saying "not judged: Full access". The chat goes back to
// Full auto after. Nothing leaves the machine: the fake model runs the line.
import { expect, test } from './fixtures'
import { contrasts, level, openFreshConversation } from './helpers'

test('Full access is picked once with its confirm, wears its mark, and a line the judge would look at runs unjudged', async ({
  page,
}) => {
  test.setTimeout(90_000)
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  await chat.getByRole('button', { name: /^Permission level:/ }).click()
  await chat.getByRole('menuitemradio', { name: 'Full access' }).click()
  const asked = chat.getByRole('alertdialog')
  await expect(asked).toContainText('with no second look')
  await asked.getByRole('button', { name: 'Use Full access' }).click()
  await page.keyboard.press('Escape')
  const button = chat.getByRole('button', { name: 'Permission level: Full access' })
  await expect(button).toBeVisible()
  await expect(button).toHaveAttribute('data-level', 'full_access')
  await expect(page.locator('.open-chat-tab .level-full-access')).toHaveText('Full access')
  // (its warning colour reads on its ground, light and dark: the button and the tab's mark)
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    for (const marked of [button, page.locator('.open-chat-tab .level-full-access')])
      expect((await marked.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))

  await page.getByLabel('Message', { exact: true }).fill('Judge 109: run python hello.py .env')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Ran it, 109.', { exact: true })).toBeVisible({ timeout: 20_000 })
  await expect(chat.locator('.tool-row-note', { hasText: 'not judged: Full access' })).toHaveCount(1)
  await expect(chat.locator('.tool-row-note', { hasText: 'KOLONİ saw: ' })).toHaveCount(1)

  // (back to Full auto: no confirm that way, and the mark goes)
  await level(page, 'full_auto')
  await expect(page.locator('.open-chat-tab .level-full-access')).toHaveCount(0)
})
