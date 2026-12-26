// 0.2.3: the Chats page as a comb of what matters now and a list of the rest. A press on a cell and on a row opens the
// chat; the filter works from the keyboard; it reads in both themes and holds at phone width.
import { expect, test } from './fixtures'
import { OWN, answerAsk, contrasts, messageBox, openFreshConversation, rail } from './helpers'

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: a chat that waits has a cell, one that is done a row; each opens, and the filter works by keyboard`, async ({
    page,
  }) => {
    test.setTimeout(90_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const stamp = Date.now()
    const name = async (id: string, title: string) =>
      expect((await page.request.patch(`/api/conversations/${id}`, { data: { title }, headers: OWN })).ok()).toBe(true)
    const chat = page.getByRole('region', { name: 'Chat' })
    const done = `comb done ${stamp}`
    const waits = `comb waits ${stamp}`

    const doneId = await openFreshConversation(page)
    await messageBox(page).fill('hello')
    await messageBox(page).press('Enter')
    await expect(chat.getByText('Hello! Ask me to read or change a file.')).toBeVisible({ timeout: 20_000 })
    await name(doneId, done)
    const waitsId = await openFreshConversation(page)
    await messageBox(page).fill(`flip the agents file, comb ${theme}`)
    await messageBox(page).press('Enter')
    await expect(chat.getByRole('form', { name: 'Orchestrator asks' })).toBeVisible({ timeout: 20_000 })
    await name(waitsId, waits)

    await rail(page, 'Chats').click()
    const list = page.locator('.conv-page')
    const comb = list.getByRole('region', { name: 'Now', exact: true })
    const others = list.getByRole('group', { name: 'The other chats' })
    const cell = comb.getByRole('button', { name: new RegExp(`^${waits}`) })
    const row = others.getByRole('button', { name: new RegExp(`^${done}`) })
    await expect(cell).toContainText('Question', { timeout: 20_000 })
    await expect(row).toContainText('Done')
    // In one place only.
    await expect(others.getByRole('button', { name: new RegExp(waits) })).toHaveCount(0)
    await expect(comb.getByRole('button', { name: new RegExp(done) })).toHaveCount(0)
    expect((await list.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    // Under the mouse no cell moves: a chat that gets an answer meanwhile has its cell once the mouse has left.
    const fresh = comb.getByRole('button', { name: /^New chat in/ })
    await fresh.hover()
    const spot = await fresh.boundingBox()
    const sent = { headers: OWN, data: { content: 'hello' } }
    expect((await page.request.post(`/api/conversations/${doneId}/messages`, sent)).ok()).toBe(true)
    await expect(row).toContainText('Done · not seen', { timeout: 20_000 })
    expect(await fresh.boundingBox()).toEqual(spot)
    await list.getByRole('heading', { name: 'Chats', exact: true }).hover()
    const ended = comb.getByRole('button', { name: new RegExp(`^${done}`) })
    await expect(ended).toContainText('Done, not seen')
    await expect(row).toHaveCount(0)
    // (Opened, it is seen: a row again.)
    await ended.click()
    await expect(page.getByRole('banner').getByText(done, { exact: true })).toBeVisible()
    // (Seen once its event stream is open: a chat left before that stays "not seen".)
    const unseen = async () => {
      const board = await (await page.request.get('/api/board')).json()
      return board.conversations.find((c: { conversation_id: string }) => c.conversation_id === doneId).unseen
    }
    await expect.poll(unseen).toBe(false)
    await rail(page, 'Chats').click()
    await expect(row).toContainText('Done')

    // The filter, by keyboard: the next stops after the comb, whose cells are one stop.
    await cell.focus()
    await page.keyboard.press('Tab')
    await expect(others.getByRole('button', { name: 'All', exact: true })).toBeFocused()
    await page.keyboard.press('Tab')
    const waiting = others.getByRole('button', { name: /^\d+ waits? for you$/ })
    await expect(waiting).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(waiting).toHaveAttribute('aria-pressed', 'true')
    await expect(row).toHaveCount(0)
    await expect(cell).toBeVisible()
    await page.keyboard.press('Space')
    await expect(row).toBeVisible()

    // A press opens the chat at once: from its row, and from its cell.
    await row.click()
    await expect(page.getByRole('banner').getByText(done, { exact: true })).toBeVisible()
    await rail(page, 'Chats').click()
    await cell.click()
    await expect(page.getByRole('banner').getByText(waits, { exact: true })).toBeVisible()

    // A phone: nothing scrolls sideways, and the cells' words stay in them.
    await rail(page, 'Chats').click()
    await expect(cell).toBeVisible()
    await page.setViewportSize({ width: 390, height: 844 })
    await expect
      .poll(() =>
        list.evaluate(
          el => el.scrollWidth > el.clientWidth || document.documentElement.scrollWidth > window.innerWidth,
        ),
      )
      .toBe(false)
    const box = (await cell.boundingBox())!
    expect(box.x).toBeGreaterThanOrEqual(0)
    expect(box.x + box.width).toBeLessThanOrEqual(390)

    // (Answered: what runs after finds nothing waiting.)
    await page.setViewportSize({ width: 1280, height: 800 })
    await cell.click()
    await answerAsk(chat)
    await expect(page.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible({ timeout: 20_000 })
  })
