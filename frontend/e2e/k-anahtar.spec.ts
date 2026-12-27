// The link to KOLONİ (the user, 26 Dec 2026): a second browser at the plain address is told where the link is; the one
// copied in Settings › Your data opens it there, and the plain address works in it from then on. A new link itself is
// not made here - this run's key is given to every spec (KOLONI_PAGE_KEY), which the server says instead.
import { expect, test } from './fixtures'
import { appSettings, contrasts, LINK } from './helpers'
import { APP_URL, PAGE_KEY } from './paths.mjs'

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme the link copied in Settings opens KOLONİ in another browser, once and for good`, async ({
    page,
    browser,
  }) => {
    await page.context().grantPermissions(['clipboard-read', 'clipboard-write'], { origin: APP_URL })
    await page.addInitScript(given => localStorage.setItem('koloni-theme', given), theme)
    await page.goto(LINK)

    const other = await browser.newContext({ baseURL: APP_URL, viewport: { width: 420, height: 700 } })
    try {
      const there = await other.newPage()
      await there.addInitScript(given => localStorage.setItem('koloni-theme', given), theme)
      await there.goto('/')
      const note = there.getByRole('alert')
      await expect(note).toContainText('Open KOLONİ from the link in its window')
      await expect(note).toContainText('Settings › Your data › Copy the link')
      await expect(there.getByRole('button')).toHaveCount(0)
      expect((await note.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
      expect(await there.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)

      await appSettings(page, 'Your data')
      const part = page.getByRole('region', { name: 'The link to KOLONİ' })
      await part.getByRole('button', { name: 'Copy the link' }).click()
      await expect(part.getByRole('status')).toContainText(
        'Copied. Whoever has this link can use KOLONİ on this computer.',
      )
      expect((await part.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
      const link = await page.evaluate(() => navigator.clipboard.readText())
      expect(link).toBe(`${APP_URL}/#key=${PAGE_KEY}`)

      // (Pasted into the very tab that was refused: only its hash changes, and the page starts again.)
      await there.goto(link)
      await expect(there.getByRole('alert')).toHaveCount(0)
      await expect(there.getByRole('button').first()).toBeVisible()
      await expect.poll(() => there.url()).not.toContain('key=')
      await there.goto('/')
      await expect(there.getByRole('button').first()).toBeVisible()
      await there.reload()
      await expect(there.getByRole('button').first()).toBeVisible()
      await expect(there.getByRole('alert')).toHaveCount(0)

      await part.getByRole('button', { name: 'Make a new link' }).click()
      // (It asks first: the old link and every other browser stop working.)
      await part.getByRole('alertdialog').getByRole('button', { name: 'Make a new link' }).click()
      await expect(part.getByRole('alert')).toContainText('KOLONI_PAGE_KEY sets the link')
      await page.screenshot({ path: test.info().outputPath(`link-${theme}.png`) })
      await there.reload()
      await expect(there.getByRole('button').first()).toBeVisible() // (the old one stays)
    } finally {
      await other.close()
    }
  })
