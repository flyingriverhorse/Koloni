import { readFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import { openFreshConversation, OWN } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const RULE = 'From now on, tests live under tests/unit in this repo.'
const PREFERENCE = 'From now on, answers stay short.'
const HERE = 'From now on, answers stay plain in this project.'
const ALONE = 'From now on, answers stay plain.'

/** The folder's own rules file, as KOLONİ writes it beside the saved rules; '' where there is none. */
const rulesFile = () => {
  try {
    return readFileSync(path.join(PROJECT_DIR, '.koloni', 'rules.md'), 'utf8')
  } catch {
    return ''
  }
}

async function wish(page: Page, said: string) {
  await page.getByLabel('Message', { exact: true }).fill(said)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const card = page.getByRole('region', { name: 'Suggested by the Orchestrator' })
  await expect(card).toContainText('heard a wish for this project', { timeout: 15_000 })
  await expect(card).toContainText(`Keep this: ${said}?`)
  // The Orchestrator's scope orders the answers: its pick first.
  await expect(card.getByRole('button')).toHaveText(['This project', 'Every project', 'Not now'])
  return card
}

/** Settings › New preferences from your words: Ask me first, or Add them, tell me (the default). */
const askFirst = async (page: Page, mode: 'ask' | 'add') =>
  expect((await page.request.put('/api/preferences/from-words', { data: { mode }, headers: OWN })).ok()).toBe(true)

test.afterEach(({ page }) => askFirst(page, 'add'))

test('a wish for this project alone is kept by itself: the chat says so with Undo, the rules file is as it was until Keep as mine', async ({
  page,
}) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  const before = rulesFile()
  const line = chat.getByRole('note').filter({ hasText: 'Kept for this project: ' })
  const rules = page.getByRole('group', { name: 'Kept from your words for this project' })
  const memory = page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Memory', exact: true })

  await page.getByLabel('Message', { exact: true }).fill(HERE)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(line).toContainText(HERE, { timeout: 15_000 })
  await expect(page.getByRole('region', { name: 'Suggested by the Orchestrator' })).toHaveCount(0)
  await memory.click()
  await page.getByRole('tab', { name: /^Your rules/ }).click()
  await expect(rules).toContainText('added by itself: not counted where KOLONİ decides')
  expect(rulesFile()).toBe(before)
  await rules.getByRole('button', { name: 'Keep as mine' }).click()
  await expect.poll(rulesFile).toContain(HERE)
  await rules.getByRole('button', { name: 'Remove' }).click()
  await expect(rules).toHaveCount(0)
  await expect.poll(rulesFile).not.toContain(HERE)

  // Undone where it was said, it is gone from the page too.
  await openFreshConversation(page)
  await page.getByLabel('Message', { exact: true }).fill(HERE)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(line).toContainText(HERE, { timeout: 15_000 })
  await line.getByRole('button', { name: 'Undo' }).click()
  await expect(line).toContainText('undone')
  await memory.click()
  await page.getByRole('tab', { name: /^Your rules/ }).click()
  await expect(rules).toHaveCount(0)
})

test('with Ask me first a wish heard for this project waits on its card: This project into the rules, Every project into your preferences', async ({
  page,
}) => {
  await openFreshConversation(page)
  await askFirst(page, 'ask')
  const chat = page.getByRole('region', { name: 'Chat' })

  // Nothing is written before the click: the card waits, the rules file is as it was.
  const before = rulesFile()
  let card = await wish(page, RULE)
  await expect(chat.getByText('It waits for you on a card.')).toBeVisible()
  expect(rulesFile()).toBe(before)
  await card.getByRole('button', { name: 'This project' }).click()
  await expect(card).toHaveCount(0)
  await expect.poll(rulesFile).toContain(RULE)

  card = await wish(page, PREFERENCE)
  await card.getByRole('button', { name: 'Every project' }).click()
  await expect(card).toHaveCount(0)
  expect(rulesFile()).not.toContain(PREFERENCE)

  await askFirst(page, 'add')
  // A wish for every project, typed alone: added by itself, with Undo - not counted where KOLONİ decides.
  await page.getByLabel('Message', { exact: true }).fill(ALONE)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Added it for you.')).toBeVisible({ timeout: 15_000 })

  // The Memory page lists each kept line under its box, with where it came from, Move and Remove.
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Memory', exact: true }).click()
  await page.getByRole('tab', { name: /^Your rules/ }).click()
  const rules = page.getByRole('group', { name: 'Kept from your words for this project' })
  const preferences = page.getByRole('group', { name: 'Kept from your words for every project' })
  await expect(rules).toContainText(RULE)
  await expect(rules).toContainText('for this project · from the chat')
  await expect(preferences).toContainText(PREFERENCE)
  // Keep as mine: the line added by itself counts where KOLONİ decides from now on.
  const alone = preferences.getByRole('article').filter({ hasText: ALONE })
  await expect(alone).toContainText('added by itself: not counted where KOLONİ decides')
  await expect(preferences.getByRole('button', { name: 'Keep as mine' })).toHaveCount(1)
  await alone.getByRole('button', { name: 'Keep as mine' }).click()
  await expect(alone).not.toContainText('added by itself')
  await expect(preferences.getByRole('button', { name: 'Keep as mine' })).toHaveCount(0)
  await alone.getByRole('button', { name: 'Remove' }).click()
  await expect(alone).toHaveCount(0)
  await rules.getByRole('button', { name: 'Remove' }).click()
  await expect(rules).toHaveCount(0)
  await expect.poll(rulesFile).not.toContain(RULE)
  await preferences.getByRole('button', { name: 'Remove' }).click()
  await expect(preferences).toHaveCount(0)
})
