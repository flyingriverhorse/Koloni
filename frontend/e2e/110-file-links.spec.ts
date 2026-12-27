// k-dosya-ac (0.1.12) in the browser: a link in an answer to a file of the project opens the Workspace on that file -
// no web link, no tab of the app's own address - and the Workspace's Show in folder and Open post the file's path.
// The two requests are caught here and answered: a test never opens the real file manager or a program.
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { middleTabs, openFreshConversation } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

const DECK = path.join(PROJECT_DIR, 'reports', 'sales-k.pptx')

test.afterAll(() => rmSync(path.join(PROJECT_DIR, 'reports'), { recursive: true, force: true }))

test('a link to a file of the project opens the Workspace on it; Show in folder and Open post its path, caught here', async ({
  page,
}) => {
  test.setTimeout(60_000)
  // Every way to the system is caught first: the backend is never asked to start anything.
  const posted: { what: string; body: unknown }[] = []
  await page.route(/\/api\/projects\/[^/]+\/(reveal|open-file)(\?.*)?$/, async route => {
    posted.push({
      what: new URL(route.request().url()).pathname.split('/').at(-1)!,
      body: route.request().postDataJSON(),
    })
    await route.fulfill({ status: 204 })
  })
  // (the file the answer names, as an agent wrote it: not text)
  mkdirSync(path.dirname(DECK), { recursive: true })
  writeFileSync(DECK, Buffer.from([0x50, 0x4b, 0x03, 0x04, 0x00, 0x00, 0xff, 0xfe]))
  await openFreshConversation(page)
  await page.getByLabel('Message', { exact: true }).fill('make the deck k-dosya-ac')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const chat = page.getByRole('region', { name: 'Chat' })
  const link = chat.getByRole('button', { name: 'sales-k.pptx', exact: true })
  await expect(link).toBeVisible({ timeout: 20_000 })
  // no web link to it anywhere in the chat
  await expect(chat.locator('a[href*="sales-k"]')).toHaveCount(0)
  const pages = page.context().pages().length
  await link.click()
  const workspace = page.getByRole('region', { name: 'Workspace' })
  await expect(middleTabs(page).getByRole('tab', { name: 'sales-k.pptx', selected: true })).toBeVisible()
  await expect(workspace.getByText('Not text: there is no code to show.')).toBeVisible()
  expect(page.context().pages()).toHaveLength(pages)
  const empty = workspace.locator('.view-empty')
  await empty.getByRole('button', { name: 'Show sales-k.pptx in its folder' }).click()
  await empty.getByRole('button', { name: 'Open sales-k.pptx with its program' }).click()
  await expect
    .poll(() => posted)
    .toEqual([
      { what: 'reveal', body: { path: 'reports/sales-k.pptx' } },
      { what: 'open-file', body: { path: 'reports/sales-k.pptx' } },
    ])
  await expect(workspace.getByRole('alert')).toHaveCount(0)
})
