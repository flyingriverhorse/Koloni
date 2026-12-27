// 0.2.3: the Orchestrator's steps are one line over the message box while it works, from its last update_plan call - also
// after a reload, as they are on record -, which opens upwards; in the answer one quiet line stays, with what was not done
// once it is stopped. No row of the tool stands beside it, and both read at 4.5 in both themes.
import { expect, test, type Locator } from './fixtures'
import { contrasts, messageBox, openFreshConversation, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: the steps at work, stopped, and done`, async ({ page }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    const send = async (words: string) => {
      await messageBox(page).fill(words)
      await messageBox(page).press('Enter')
    }
    const reads = async (name: string, at: Locator) => {
      const pieces = await at.evaluate(contrasts)
      expect(pieces.length).toBeGreaterThan(0)
      expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
      if (!process.env.KOLONI_SHOTS) return
      await shot(page, `steps-${name}-${theme}`)
      const narrow = await page.addStyleTag({ content: '.stage { --chat-w: 420px !important; }' })
      await shot(chat, `steps-${name}-${theme}-420`)
      await narrow.evaluate(el => el.remove())
    }
    const quiet = chat.locator('.step-list').last()

    await send('add a dark mode, in four steps')
    const line = chat.getByRole('button', { name: /^Steps:/ })
    await expect(line).toContainText('2 of 4 done', { timeout: 20_000 })
    await expect(line).toContainText('Write the tests')
    await expect(line).toContainText('Orchestrator')
    await expect(quiet.locator('summary')).toHaveText('Steps · 2 of 4 done')
    await expect(chat.getByText(/update_plan/)).toHaveCount(0)
    await page.reload()
    await expect(line).toContainText('2 of 4 done')
    await reads('work', chat.locator('.steps-line'))
    // It stands right over the message box, and its list opens upwards over the chat, not over the box.
    await line.press('Enter')
    const list = chat.getByRole('region', { name: 'Steps', exact: true })
    await expect(list.getByRole('listitem')).toHaveCount(4)
    const [above, itself, box] = await Promise.all(
      [list, line, messageBox(page)].map(async one => (await one.boundingBox())!),
    )
    expect(above.y + above.height).toBeLessThanOrEqual(itself.y)
    expect(itself.y + itself.height).toBeLessThanOrEqual(box.y)
    await reads('work-open', chat.locator('.steps-line'))
    await page.keyboard.press('Escape')
    await expect(list).toHaveCount(0)
    await expect(line).toBeFocused()

    await chat.getByRole('button', { name: 'Stop', exact: true }).click()
    await expect(line).toHaveCount(0)
    await expect(quiet.locator('summary')).toContainText('Stopped · 2 of 4 steps ticked')
    await expect(quiet.locator('summary')).toContainText('Not ticked: Write the tests · Check it in the browser')
    await page.reload()
    await expect(quiet.locator('summary')).toContainText('Stopped · 2 of 4 steps ticked')
    await reads('stopped', quiet)

    await send('add a dark mode, in four steps and finish')
    const done = chat.getByText('4 of 4 steps done')
    await expect(done).toBeVisible({ timeout: 20_000 })
    await expect(chat.getByText('Dark mode is in the settings page.')).toBeVisible()
    await expect(line).toHaveCount(0)
    await reads('done', quiet)
    await done.click()
    await expect(quiet.getByRole('listitem')).toHaveCount(5)
    await expect(quiet.getByText('Left out: the settings page names them')).toBeVisible()
    await reads('done-open', quiet)
  })
