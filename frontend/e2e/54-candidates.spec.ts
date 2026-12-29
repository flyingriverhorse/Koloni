// Candidates from the chat (0.2.0): "/candidates 2 try it, c1e" is sent as typed, the wish with it (no dialog). The
// Orchestrator opens two Coders as ordinary agents, each on a git branch of its own; KOLONİ measures each as it ends
// and, with the last report, says its order of them - with no measure command its facts, as here in light; the woken
// answer takes Coder 2's work in - c1e.py in the project - and the other waits on its card. More's Evolve puts /evolve in the box. KOLONİ's lines read at 4.5 in both themes.
import { existsSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, contrasts, messageBox, openFreshConversation, repoProject, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: /candidates 2 opens two Coders on branches, KOLONİ's word on both, one taken in; Evolve, from the menu, fills the box`, async ({
    page,
  }) => {
    test.setTimeout(90_000)
    const root = repoProject(`54-${theme}`)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const cid = await openFreshConversation(page, { leadWrites: false, root })
    const patched = await page.request.patch(`/api/conversations/${cid}`, {
      data: { permission_mode: 'full_auto' },
      headers: OWN,
    })
    expect(patched.ok()).toBe(true)
    if (theme === 'dark') {
      const { conversation } = await (await page.request.get(`/api/conversations/${cid}`)).json()
      const measured = await page.request.patch(`/api/projects/${conversation.project_id}`, {
        data: { measure_command: 'echo 50' },
        headers: OWN,
      })
      expect(measured.ok()).toBe(true)
    }
    const chat = page.getByRole('region', { name: 'Chat' })

    // The `/` menu offers it, with Settings' number; the message goes as typed, the wish with it.
    await messageBox(page).fill('/cand')
    await expect(chat.getByRole('option', { name: /^\/candidates/ })).toContainText(
      'at most 3 - Settings › Limits and money',
    )
    const sent = page.waitForRequest(r => r.method() === 'POST' && r.url().endsWith(`/conversations/${cid}/messages`))
    await messageBox(page).fill('/candidates 2 try it, c1e')
    await messageBox(page).press('Enter')
    const body = (await sent).postDataJSON()
    expect(body.content).toBe('/candidates 2 try it, c1e')
    expect(body.candidates).toEqual({ kind: 'candidates', most: 2 })

    // Each measured as it ends, then KOLONİ's word on both; the Orchestrator takes one in, the other waits on its card.
    await expect(chat.getByText(/^KOLONİ measured Coder's work on its branch/)).toBeVisible({ timeout: 40_000 })
    await expect(chat.getByText(/^KOLONİ measured Coder 2's work on its branch/)).toBeVisible({ timeout: 40_000 })
    const order = chat.getByText(
      theme === 'dark' ? /^KOLONİ's order of the 2 candidates/ : /^KOLONİ's facts on the 2 candidates/,
    )
    await expect(order).toBeVisible({ timeout: 40_000 })
    expect((await order.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    if (process.env.KOLONI_SHOTS) await shot(order, `54-candidates-order-${theme}`)
    await expect(chat.getByText('Took in Coder 2.')).toBeVisible({ timeout: 40_000 })
    await expect.poll(() => existsSync(path.join(root, 'c1e.py')), { timeout: 20_000 }).toBe(true)

    // Evolve, picked in the `/` menu, puts its command in the box.
    await messageBox(page).fill('/evolve')
    await messageBox(page).press('Enter')
    await expect(messageBox(page)).toHaveValue('/evolve ')
    await messageBox(page).fill('')
  })
