import os from 'node:os'
import path from 'node:path'
import { expect, test } from './fixtures'
import { openFreshConversation, settled } from './helpers'
import { REPO_ROOT } from './paths.mjs'

// The landing page's one picture the guide has not (pages/assets/ways/discussion.png), as guide-shots.spec.ts takes the
// guide's: on request (KOLONI_SHOTS=1), light, at 1280×800. The page's others are copies of the guide's.
test.skip(!process.env.KOLONI_SHOTS, 'the landing page’s picture is taken with KOLONI_SHOTS=1')
test.use({ viewport: { width: 1280, height: 800 } })
test.beforeEach(({ page }) => page.addInitScript(() => localStorage.setItem('koloni-theme', 'light')))

test('a discussion that ended, you among its speakers', async ({ page }) => {
  await openFreshConversation(page)
  await page.getByLabel('Message', { exact: true }).fill('discuss the greeting with the others')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const place = page.getByRole('region', { name: 'Discussion' })
  await expect(place.getByText('I would keep hi.')).toBeVisible()
  await place.getByLabel('Say something to everyone').fill('Mind the tests.')
  await place.getByRole('button', { name: 'Say' }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('We keep hi.')).toBeVisible({ timeout: 20_000 })
  await expect(place.getByText(/^Ended: /)).toBeVisible()
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(3)
  await settled(page)
  // (None of this machine's user's folders, as showsNoHome has it.)
  const shown = (await page.locator('body').innerText()).toLowerCase().replaceAll('\\', '/')
  expect(shown).not.toContain(os.homedir().toLowerCase().replaceAll('\\', '/'))
  await page.screenshot({
    path: path.join(REPO_ROOT, 'pages', 'assets', 'ways', 'discussion.png'),
    animations: 'disabled',
    caret: 'hide',
  })
})
