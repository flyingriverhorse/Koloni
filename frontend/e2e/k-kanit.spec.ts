// Kanıtlı bitiş (S1; 0.1.14 S2): after a change the Orchestrator runs the project's tests with run_checks, and Checked says under the answer what
// was checked. The backend is shared with the other specs: what is set and written here is put back.
import { rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { contrasts, level, openFreshConversation, setProject, steps } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const CHECK = `python -c "print('3 passed')"`
// Checked shows once the turn is over, its checks too: a turn you watch waits at most this long for its tests, another
// of KOLONİ's runs before them too (app/agent/proof_mixin.py END_WAIT_SECONDS) - and then says they were not run, which
// fails the "Tests passed" below: a Checked that only comes at the wait's end does not pass. Waited for itself, not the
// step that wrote the file: its words fold into the turn's steps as the turn goes on (on a loaded runner they were
// never seen in 20 s); they are read there after.
const END_WAIT = 120_000

test.afterEach(async ({ page }) => {
  rmSync(path.join(PROJECT_DIR, 'kanit.py'), { force: true })
  await setProject(page, { check_command: '', after_change: 'nothing' })
})

for (const theme of ['light', 'dark'] as const)
  test(`Checked under the answer after a code change (${theme})`, async ({ page }) => {
    test.setTimeout(END_WAIT + 30_000)
    await page.addInitScript(given => localStorage.setItem('koloni-theme', given), theme)
    await openFreshConversation(page)
    await setProject(page, { check_command: CHECK, after_change: 'check' })
    await level(page, 'auto_edit') // (the write is applied; the user's own command runs unasked)
    await page.getByLabel('Message', { exact: true }).fill('write the checked file, k-kanit')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    const checked = chat.getByRole('region', { name: 'Checked' })
    await expect(checked).toContainText(`Tests passed: ${CHECK} - 3 passed`, { timeout: END_WAIT + 5_000 })
    await steps(chat)
    await expect(chat.getByText('Wrote kanit.py.').last()).toBeVisible()
    await expect(checked.locator('[data-state="passed"]')).toHaveCount(1)
    expect((await checked.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  })
