// 0.2.3: the Orchestrator's steps are a card in its answer while it works, from its last update_plan call - also after a
// reload, as they are on record -, "Stopped" with what was not finished once it is stopped, and one line that opens once
// all are done. No row of the tool stands beside it, and it reads at 4.5 in both themes.
import { expect, test } from './fixtures'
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
    const reads = async (name: string) => {
      const pieces = await chat.locator('.step-list').last().evaluate(contrasts)
      expect(pieces.length).toBeGreaterThan(0)
      expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
      if (!process.env.KOLONI_SHOTS) return
      await shot(page, `steps-${name}-${theme}`)
      const narrow = await page.addStyleTag({ content: '.stage { --chat-w: 420px !important; }' })
      await shot(chat, `steps-${name}-${theme}-420`)
      await narrow.evaluate(el => el.remove())
    }

    await send('add a dark mode, in four steps')
    const atWork = chat.getByRole('region', { name: 'Steps', exact: true })
    await expect(atWork).toContainText('2 of 4 done', { timeout: 20_000 })
    await expect(atWork.getByRole('listitem')).toHaveCount(4)
    await expect(chat.getByText(/update_plan/)).toHaveCount(0)
    await page.reload()
    await expect(atWork).toContainText('2 of 4 done')
    await reads('work')

    await chat.getByRole('button', { name: 'Stop', exact: true }).click()
    const stopped = chat.getByRole('region', { name: 'Stopped', exact: true })
    await expect(stopped).toContainText('2 of 4 done')
    await expect(stopped.getByRole('listitem').nth(2)).toHaveText(/Write the tests\s*not finished/)
    await page.reload()
    await expect(stopped.getByRole('listitem').nth(3)).toHaveText(/Check it in the browser\s*not started/)
    await reads('stopped')

    await send('add a dark mode, in four steps and finish')
    const line = chat.getByText('4 of 4 steps done')
    await expect(line).toBeVisible({ timeout: 20_000 })
    await expect(chat.getByText('Dark mode is in the settings page.')).toBeVisible()
    await expect(chat.locator('.step-list').last().getByRole('listitem')).toHaveCount(0)
    await reads('done')
    await line.click()
    await expect(chat.locator('.step-list').last().getByRole('listitem')).toHaveCount(4)
  })
