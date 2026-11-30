// Night mode, slice 2 (0.1.11): "Your word for tonight" - one box under the tasks of the Away panel, empty when it
// opens, reached by the keyboard and readable in light and dark. What you write there goes with Go away: the night's
// job reads it in its brief, fenced as your own words, and the night's report says it.
import { expect, test, type Locator } from './fixtures'
import { contrasts, openFreshConversation, rail, say } from './helpers'

const WORD = "Keep the footer small, gece-soz - push it when it's done."

async function reads(root: Locator, least: number) {
  const pieces = await root.evaluate(contrasts)
  expect(pieces.length).toBeGreaterThanOrEqual(least)
  expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
}

test('your word for tonight goes with Go away: its job reads it in its brief, and the report says it', async ({
  page,
}) => {
  test.setTimeout(90_000)
  await openFreshConversation(page)
  await say(
    page,
    "I'm going to sleep, gece-soz: tidy the footer",
    'Two tasks are on your To-do: press Go away when you go.',
  )
  const chat = page.getByRole('region', { name: 'Chat' })
  await chat.getByRole('group', { name: 'Go away now?' }).getByRole('button', { name: 'Change' }).click()
  await expect(chat.getByRole('checkbox', { name: 'Tidy the footer, gece-soz' })).toBeChecked()

  // The box: empty, under the tasks, its hint read with it; readable in light and dark.
  const box = chat.getByRole('textbox', { name: 'Your word for tonight' })
  await expect(box).toHaveValue('')
  await expect(box).toHaveAccessibleDescription(/^Optional\. In your own words: what you want of tonight's work/)
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    await reads(chat.locator('.away-word'), 2)
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  // (by the keyboard: one Shift+Tab back from the stop time)
  await chat.getByLabel('Until').focus()
  await page.keyboard.press('Shift+Tab')
  await expect(box).toBeFocused()
  await page.keyboard.type(WORD)
  // (nothing of it overflows the panel)
  const body = chat.locator('.away-panel-body')
  expect(await body.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await chat.getByRole('button', { name: 'Go away' }).click()

  // The report says it, while the night works.
  await expect(page.locator('.composer-status')).toContainText(/Away · To-do \d+ of \d+ looked at/, { timeout: 30_000 })
  await rail(page, 'Work').click()
  const night = page.getByRole('region', { name: /^☾ While you're away, since / })
  await expect(night).toContainText(`Your word: ${WORD}`)

  // Its job's chat: the brief carries the word, as the user's own.
  await night
    .getByRole('listitem', { name: /^Tidy the footer, gece-soz: / })
    .getByRole('button', { name: 'Open its chat' })
    .click()
  const job = page.getByRole('region', { name: 'Chat' })
  await job.getByText('The whole brief').click()
  const brief = job.locator('pre.backlog-pre')
  await expect(brief).toBeVisible()
  await expect(brief).toContainText(`The user's word for tonight, written as they went away`)
  await expect(brief).toContainText(WORD)
  await page.getByRole('button', { name: 'I’m back' }).first().click()
  await expect(page.getByRole('button', { name: 'I’m back' })).toHaveCount(0, { timeout: 10_000 })

  // The ended night's report says it too - on screen, so the night is seen and the specs after this one are not taken
  // to it; at a narrow width the line wraps inside its box.
  await rail(page, 'Work').click()
  const ended = page.getByRole('region', { name: /^Last night/ })
  await expect(ended).toContainText(`Your word: ${WORD}`, { timeout: 10_000 })
  await page.setViewportSize({ width: 480, height: 900 })
  const line = ended.locator('.ready-word')
  expect(await line.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
})
