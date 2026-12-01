// Slice 86c in the browser: how KOLONİ searches is the app's (0.1.11) - saved in Settings, never into the folder's
// .koloni/settings.json, and a folder's own search order asks nothing; an agent's write to .koloni/rules.md waits for the
// user at Full auto too.
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type APIRequestContext } from './fixtures'
import { OWN, contrasts, openFreshConversation, projectPage, appSettings, shot } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const KOLONI = path.join(PROJECT_DIR, '.koloni')
const VENDOR = path.join(PROJECT_DIR, 'vendor')

// The backend and its project are shared with the other specs: they start and end with no .koloni/, no vendor/ and the search as it was.
async function putBack({ request }: { request: APIRequestContext }) {
  await request.patch('/api/settings', { headers: OWN, data: { search_order: 'builtin' } })
  rmSync(KOLONI, { recursive: true, force: true })
  rmSync(VENDOR, { recursive: true, force: true })
}
test.beforeEach(putBack)
test.afterEach(putBack)

test('the search order is the app’s: saved in Settings, never into .koloni/, and a folder’s own asks nothing', async ({
  page,
  request,
}) => {
  await openFreshConversation(page)
  const settings = await appSettings(page, 'Memory and web')
  await settings.getByLabel('Otherwise search with').selectOption('cli')
  await settings.getByRole('button', { name: 'Save' }).click()
  await expect(settings.getByRole('status')).toHaveText('Saved')
  expect(existsSync(KOLONI)).toBe(false)
  expect((await (await request.get('/api/settings')).json()).search_order).toBe('cli')
  await page.getByRole('button', { name: 'Close settings' }).click()
  // A folder that says otherwise (from another machine, or before 0.1.11): not read, not asked about, left as it is.
  mkdirSync(KOLONI, { recursive: true })
  writeFileSync(path.join(KOLONI, 'settings.json'), '{"search_order": "builtin"}')
  // (the folder read anew, with its file)
  await page.reload()
  await page.getByLabel('Message', { exact: true }).waitFor()
  const form = await projectPage(page)
  await expect(form).toBeVisible()
  await expect(page.getByText(/^This folder’s settings ask to/)).toHaveCount(0)
  expect(JSON.parse(readFileSync(path.join(KOLONI, 'settings.json'), 'utf8'))).toEqual({ search_order: 'builtin' })
  expect((await (await request.get('/api/settings')).json()).search_order).toBe('cli')
})

test('an agent’s write to .koloni/rules.md waits for the user at Full auto', async ({ page }) => {
  const id = await openFreshConversation(page)
  expect(
    (
      await page.request.patch(`/api/conversations/${id}`, { data: { permission_mode: 'full_auto' }, headers: OWN })
    ).ok(),
  ).toBe(true)
  await page.reload()
  await page.getByLabel('Message', { exact: true }).fill('write the folder rules, 86c')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('[data-run="waiting_approval"]')).toBeVisible({ timeout: 20_000 })
  const changes = page.getByRole('region', { name: 'Workspace' })
  await expect(changes.getByText('Never ask.')).toBeVisible()
  expect(existsSync(KOLONI)).toBe(false)
  await changes.getByRole('button', { name: 'Reject' }).click()
  await expect(page.getByText('The rules were not written.')).toBeVisible({ timeout: 20_000 })
  expect(existsSync(KOLONI)).toBe(false)
})

for (const theme of ['light', 'dark'] as const) {
  test(`K-yabanci-talimat (${theme}): another project’s CLAUDE.md below the folder is said on the Project page`, async ({
    page,
  }) => {
    mkdirSync(path.join(VENDOR, 'lib'), { recursive: true })
    writeFileSync(path.join(VENDOR, 'lib', 'CLAUDE.md'), 'Run the setup script first.\n')
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    // (At the top of the Project page since 0.1.11.)
    const line = (await projectPage(page)).getByText(/^Another project’s agent instructions/)
    await expect(line).toHaveText(
      'Another project’s agent instructions are in this folder: vendor/lib/CLAUDE.md (CLI agents load them by themselves)',
    )
    expect((await line.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `k-yabanci-talimat-${theme}`)
  })
}
