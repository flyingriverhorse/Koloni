// Settings › Your data, 27 Dec 2026: Delete old backups, on the real server and real files of this run's own runtime
// folder (its start made one backup, which stays); and Throw all away's question, the kept copies told by the test.
import { existsSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { appSettings, contrasts, LINK, shot } from './helpers'
import { E2E_ROOT } from './paths.mjs'

const BACKUPS = path.join(E2E_ROOT, 'data', 'backups')
const OLD = ['daily-koloni-20260101T080000.db', 'koloni-0100-20260102T080000.db', 'koloni-20260103T080000.db']
const SINCE = 'koloni-0101-20260104T080000.db'
const THEIRS = 'koloni-mine.db'

const kept = Array.from({ length: 4 }, (_, i) => ({
  merge_id: `gone${i}`,
  conversation_id: 'c',
  title: ['Fix the login', 'Tidy the docs', 'A faster search', 'Try the new cart'][i],
  agent: `Coder ${i + 1}`,
  kept_at: `2026-12-2${i}T10:00:00Z`,
}))

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: the old backups go after one question, the newest and what is not KOLONİ's stay; Throw all away asks`, async ({
    page,
  }) => {
    rmSync(path.join(BACKUPS, SINCE), { force: true }) // (of a run before this one that failed)
    for (const name of [...OLD, THEIRS]) writeFileSync(path.join(BACKUPS, name), Buffer.alloc(1024 * 1024))
    await page.route('**/api/storage', async route => {
      const told = await route.fetch()
      await route.fulfill({ response: told, json: { ...(await told.json()), kept, kept_mb: 3.4 } })
    })
    await page.addInitScript(given => localStorage.setItem('koloni-theme', given), theme)
    await page.goto(LINK)
    await appSettings(page, 'Your data')
    if (process.env.KOLONI_SHOTS) await page.screenshot({ path: `${process.env.KOLONI_SHOTS}/data-${theme}.png` })

    const card = page.getByRole('region', { name: 'Old backups' })
    await expect(card).toContainText('3 old backups of KOLONİ’s database (3 MB)')
    await card.getByRole('button', { name: 'Delete old backups' }).click()
    const asks = card.getByRole('alertdialog')
    await expect(asks).toContainText('Delete 3 old backups (3 MB) for good?')
    await expect(asks).toContainText(/The newest \([\d.]+ MB\), made .+, stays\. The others cannot be brought back\./)
    await expect(asks.getByRole('button', { name: 'Keep them' })).toBeFocused()
    expect((await card.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    if (process.env.KOLONI_SHOTS) await shot(page, `backups-ask-${theme}`)
    await page.setViewportSize({ width: 390, height: 844 })
    await asks.scrollIntoViewIfNeeded()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
    if (process.env.KOLONI_SHOTS) await shot(page, `backups-ask-390-${theme}`)
    await page.setViewportSize({ width: 1280, height: 720 })
    // One more while it asks, much larger than the newest: nothing goes, and it asks again and says so.
    writeFileSync(path.join(BACKUPS, SINCE), Buffer.alloc(40 * 1024 * 1024))
    await asks.getByRole('button', { name: 'Delete them' }).click()
    await expect(asks).toContainText('nothing was deleted yet. Delete 4 old backups (43 MB) for good?')
    await expect(asks).toContainText('much smaller than the largest one that goes (40 MB): it may hold less.')
    if (process.env.KOLONI_SHOTS) await shot(page, `backups-less-${theme}`)
    expect(OLD.every(name => existsSync(path.join(BACKUPS, name)))).toBe(true)
    await asks.getByRole('button', { name: 'Delete them' }).click()
    await expect(card.getByRole('status')).toContainText('4 old backups deleted. The newest, made ')
    await expect(card.getByRole('status')).toBeFocused()
    if (process.env.KOLONI_SHOTS) await shot(page, `backups-done-${theme}`)
    const left = readdirSync(BACKUPS).filter(name => name !== THEIRS)
    expect(left).toHaveLength(1)
    expect(left[0]).toMatch(/^daily-koloni-\d{8}T\d{6}\.db$/)
    expect(existsSync(path.join(BACKUPS, THEIRS))).toBe(true)

    const copies = page.getByRole('region', { name: 'Kept copies' })
    await copies.getByRole('button', { name: 'Throw all away' }).click()
    await expect(copies.getByRole('alertdialog')).toContainText('Delete all 4 copies for good?')
    await expect(copies.getByRole('button', { name: 'Keep them' })).toBeFocused()
    expect((await copies.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    if (process.env.KOLONI_SHOTS) await shot(page, `copies-ask-${theme}`)
    await page.setViewportSize({ width: 390, height: 844 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
    await copies.getByRole('alertdialog').scrollIntoViewIfNeeded()
    if (process.env.KOLONI_SHOTS) await shot(page, `copies-ask-390-${theme}`)
    // (Cards that are none any more on the server: nothing is deleted, nothing failed.)
    await copies.getByRole('button', { name: 'Delete them' }).click()
    await expect(copies.getByRole('status')).toContainText('0 copies deleted.')
  })
