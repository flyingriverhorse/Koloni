// k-use-it (0.1.11; 0.1.14 S2: the Orchestrator runs run_checks itself): a test command it named asks once a project - "Use it?", with Use it and Not this in
// place of Run once · Always run · Reject. Use it makes it the project's own test command: the next turn runs it with no
// card. Not this turns it down: the next turn runs nothing and asks nothing, and Checked says why and how to change it.
// The backend is shared with the other specs: what is set and written here is put back.
import { rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import { contrasts, e2eProject, level, openFreshConversation, setProject } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// A turn you watch waits at most this long for its tests (app/agent/proof_mixin.py END_WAIT_SECONDS): see k-kanit.
const END_WAIT = 120_000
const ASKED = 'The Orchestrator says this project’s tests run with python check.py. Use it?'
const TURNED = 'Tests not run: you turned down python check.py on its card'

test.afterEach(async ({ page }) => {
  rmSync(path.join(PROJECT_DIR, 'useit.py'), { force: true })
  await setProject(page, { check_command: '', after_change: 'nothing', forget_tests_found: true })
})

async function send(page: Page, text: string) {
  await page.getByLabel('Message', { exact: true }).fill(text)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
}

/** A turn that writes a file, at Auto-edit, in a project with no test command: the Orchestrator runs its checks with
 *  run_checks, naming `python check.py` - and its card asks "Use it?". */
async function theCard(page: Page) {
  await openFreshConversation(page)
  await setProject(page, { check_command: '', after_change: 'check', forget_tests_found: true })
  await level(page, 'auto_edit')
  await send(page, 'write the file, k-use-it')
  const card = page.getByRole('region', { name: 'Chat' }).locator('.cmd-approval').filter({ hasText: 'Use it?' })
  await expect(card.locator('.cmd-approval-kicker')).toHaveText(ASKED, { timeout: END_WAIT })
  await expect(card.getByRole('button')).toHaveText(['Use it', 'Not this'])
  await expect(card).toContainText('KOLONİ runs it after every change from now on, in every chat of this project')
  return card
}

for (const theme of ['light', 'dark'] as const)
  test(`Use it makes the named command the project’s own; the next turn asks nothing (${theme})`, async ({ page }) => {
    test.setTimeout(2 * END_WAIT + 30_000)
    await page.addInitScript(given => localStorage.setItem('koloni-theme', given), theme)
    const card = await theCard(page)
    expect((await card.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await card.getByRole('button', { name: 'Use it', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    const checked = chat.getByRole('region', { name: 'Checked' })
    await expect(checked.last()).toContainText('Tests passed: python check.py', { timeout: END_WAIT })
    const pid = await e2eProject(page)
    const project = await (await page.request.get(`/api/projects/${pid}`)).json()
    expect([project.test_commands, project.tests_found]).toEqual([{ './': 'python check.py' }, {}])
    await send(page, 'and again, k-use-it')
    await expect(checked).toHaveCount(2, { timeout: END_WAIT })
    await expect(checked.last()).toContainText('Tests passed: python check.py')
    await expect(chat.locator('.cmd-approval')).toHaveCount(0)
  })

test('Not this turns the named command down: the next turn runs nothing, asks nothing, and Checked says why', async ({
  page,
}) => {
  test.setTimeout(2 * END_WAIT + 30_000)
  const card = await theCard(page)
  await card.getByRole('button', { name: 'Not this', exact: true }).click()
  const chat = page.getByRole('region', { name: 'Chat' })
  const checked = chat.getByRole('region', { name: 'Checked' })
  await expect(checked.last()).toContainText(TURNED, { timeout: END_WAIT })
  await send(page, 'and again, k-use-it')
  await expect(checked).toHaveCount(2, { timeout: END_WAIT })
  await expect(checked.last()).toContainText(TURNED)
  await expect(checked.last().locator('[data-state="passed"]')).toHaveCount(0)
  await expect(chat.locator('.cmd-approval')).toHaveCount(0)
  const pid = await e2eProject(page)
  const project = await (await page.request.get(`/api/projects/${pid}`)).json()
  expect(project.tests_found['.']).toMatchObject({ command: 'python check.py', refused: true })
})
