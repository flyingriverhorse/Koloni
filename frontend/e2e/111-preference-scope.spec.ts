import { readFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import { openFreshConversation } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const RULE = 'From now on, tests live under tests/unit in this repo.'
const PREFERENCE = 'From now on, answers stay short.'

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

test('a wish heard for this project waits on its card: This project into the rules, Every project into your preferences', async ({
  page,
}) => {
  await openFreshConversation(page)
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

  // The Memory page lists each kept line under its box, with where it came from, Move and Remove.
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Memory', exact: true }).click()
  const rules = page.getByRole('group', { name: 'Kept from your words for this project' })
  const preferences = page.getByRole('group', { name: 'Kept from your words for every project' })
  await expect(rules).toContainText(RULE)
  await expect(rules).toContainText('for this project · from the chat')
  await expect(preferences).toContainText(PREFERENCE)
  await rules.getByRole('button', { name: 'Remove' }).click()
  await expect(rules).toHaveCount(0)
  await expect.poll(rulesFile).not.toContain(RULE)
  await preferences.getByRole('button', { name: 'Remove' }).click()
  await expect(preferences).toHaveCount(0)
})
