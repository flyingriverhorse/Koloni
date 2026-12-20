import { expect, test } from './fixtures'
import { contrasts, openFreshConversation, OWN, seeRow, shot } from './helpers'

// K-web-komut: with a web tool off on the Tools page, a command that reaches the internet is not run at Full auto - a
// limit of KOLONİ's own (0.2.1: never a card, and no judge's word lifts it) - and its row says why. The fake Lead's
// `curl` never runs: nothing leaves the machine.
test.use({ viewport: { width: 1440, height: 900 } })

test.afterEach(async ({ request }) => {
  expect((await request.put('/api/builtin-tools/http_request', { headers: OWN, data: { on: true } })).ok()).toBe(true)
})

for (const theme of ['light', 'dark'] as const)
  test(`web off: curl at Full auto is not run, and its row says why (${theme})`, async ({ page }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    expect(
      (await page.request.put('/api/builtin-tools/http_request', { headers: OWN, data: { on: false } })).ok(),
    ).toBe(true)
    const id = await openFreshConversation(page)
    const level = await page.request.patch(`/api/conversations/${id}`, {
      data: { permission_mode: 'full_auto' },
      headers: OWN,
    })
    expect((await level.json()).permission_mode).toBe('full_auto')
    await page.getByLabel('Message', { exact: true }).fill('fetch the page, k-web-komut')
    await page.getByRole('button', { name: 'Send', exact: true }).click()

    const chat = page.getByRole('region', { name: 'Chat' })
    await expect(chat.getByText('Left the page alone.')).toBeVisible({ timeout: 20_000 })
    await expect(chat.getByText('Run this command?')).toHaveCount(0)
    const row = chat.locator('.tool-row').filter({ hasText: 'curl https://example.com' })
    await expect(row.locator('.tool-row-note')).toHaveText(
      'Not run: web access is off on the Tools page (http_request is off), and this reaches the internet: curl',
    )
    await seeRow(chat, row)
    await shot(row, `k-web-komut-row-${theme}`)
    expect((await row.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    // (a limit of KOLONİ's own is not the judge's refusal: nothing for Not done to allow)
    const snap = await (await page.request.get(`/api/conversations/${id}`)).json()
    const curl = snap.commands.find((one: { command: string }) => one.command === 'curl https://example.com')
    expect(curl.judged).toMatchObject({ verdict: 'refuse', looked: false, not_run: true })
  })
