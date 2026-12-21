// K-ev-klasoru: a file in a CLI's own folder in the home folder is read on Full auto's judge's word, told it is that
// CLI's settings for the whole computer (0.2.1's k-yol-kartsiz: no card) - its row says what KOLONİ saw. Run with a home
// folder of its own (KOLONI_E2E_HOME): the backend is given it, and this machine's own ~/.codex is never looked at.
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { openFreshConversation } from './helpers'

const HOME = process.env.KOLONI_E2E_HOME

test("a read of Codex's settings is judged, no card, and its row says it is that CLI's settings", async ({ page }) => {
  test.skip(!HOME, 'needs a home folder of its own: KOLONI_E2E_HOME')
  const config = path.join(HOME!, '.codex', 'config.toml')
  mkdirSync(path.dirname(config), { recursive: true })
  writeFileSync(config, 'model = "e2e-model"\n')
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  await page.getByLabel('Message', { exact: true }).fill('read the codex settings')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Codex is set to e2e-model.')).toBeVisible()
  await expect(chat.getByText(/^KOLONİ saw: it is Codex's settings for this whole computer/)).toBeVisible()
  await expect(chat.getByRole('button', { name: 'Allow once' })).toHaveCount(0)
})
