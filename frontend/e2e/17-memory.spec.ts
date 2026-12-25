import { writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import { openFreshConversation, openTurns, openAgentFold } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const FACT = 'The service listens on port 8123.'

const rail = (page: Page, name: 'Memory' | 'Canvas') =>
  page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name, exact: true })

/**
 * Open the window of the last agent on the canvas that is called so: selected first, then
 * from the inspector (which moves the canvas as it opens, so a double click may miss).
 */
async function openWindowOf(page: Page, name: RegExp) {
  await page
    .locator('.react-flow__node-agent')
    .filter({ has: page.locator('.node-title', { hasText: name }) })
    .last()
    .locator('.node-title')
    .click()
  await page.getByRole('complementary', { name: 'Inspector' }).getByRole('button', { name: 'Open window' }).click()
  return page.getByRole('region', { name: 'Agent window' })
}

test('an agent writes down what it learned from a file, the chat says so, later agents are given it - until the file changes', async ({
  page,
}) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  // K-shared-bagli: the part memory played is a row on the card of whoever used it.
  const memoryNodes = page.locator('.shared-row').filter({ has: page.locator('.shared-kind-memory') })

  // Turn 1: the lead reads settings.txt and writes down what it says, with that line as the source.
  await page.getByLabel('Message', { exact: true }).fill('note the port')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Noted where the port is set.')).toBeVisible({ timeout: 15_000 })
  // Nobody was given anything, one note was written: the Lead's, on the card beside it - on hover, who wrote what.
  await expect(memoryNodes).toHaveCount(1)
  await expect(memoryNodes).toHaveText('memory1 written')
  await expect(memoryNodes).toHaveAttribute('title', `Orchestrator: ${FACT} · settings.txt:2-2`)

  // The chat says it in its own row: See unfolds the record.
  const learned = chat.getByRole('note').filter({ hasText: 'Learned: ' })
  await expect(learned).toContainText(FACT)
  await learned.getByRole('button', { name: 'See' }).click()
  await expect(learned).toContainText('settings.txt:2-2')

  // The Memory page has it among the agents' notes, with its source and how that stands; nothing waits for you.
  await rail(page, 'Memory').click()
  const core = page.getByRole('region', { name: 'Facts', exact: true })
  const fact = page.getByRole('region', { name: 'Notes', exact: true }).getByRole('article')
  await expect(fact).toHaveCount(1)
  await expect(fact).toContainText(FACT)
  await expect(fact).toContainText('noted by Orchestrator')
  await expect(fact).toContainText('settings.txt:2-2')
  await expect(fact).toContainText('source unchanged since noted')
  await expect(fact).toContainText('read by the agent in the answer it was noted in')
  await expect(fact.getByRole('img', { name: 'given to agents' })).toBeVisible()
  await expect(page.getByRole('tab', { name: /^What the project knows/ })).toHaveText('What the project knows')
  await expect(core.getByText(/You have written nothing here yet/)).toBeVisible()

  // Turn 2: the lead opens a Reviewer. The request, and the task the lead writes, name the
  // fact's subject (the port), so both are given the fact when they start.
  await rail(page, 'Canvas').click()
  await page.getByLabel('Message', { exact: true }).fill('review the port of hello.py')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The reviewer found no problems.')).toHaveCount(1, { timeout: 15_000 })
  // The canvas draws this turn only, with the part memory played in it; the first turn is a
  // row of the turn list beside it.
  const turns = page.getByRole('complementary', { name: 'Recent' }).locator('.turn-row')
  await openTurns(page)
  await expect(turns).toHaveCount(2)
  // (The fact went to the Lead - everyone's, at the top - and to the Reviewer.)
  await expect(memoryNodes).toHaveText(['memory1 fact given', 'memory1 fact given'])

  // The sub-agent's own window says what it was given, with its source.
  let own = await openWindowOf(page, /^Reviewer$/)
  // (at the head of its steps)
  await openAgentFold(own, 'Every step as recorded')
  const given = own.getByRole('group', { name: 'Given from memory' })
  await expect(given.getByRole('listitem')).toHaveCount(1)
  await expect(given).toContainText(FACT)
  await expect(given).toContainText('settings.txt:2-2')
  await own.getByRole('button', { name: 'Close agent window' }).click()
  // The side panel's card leaves that to its window (picked again: Open window closed it).
  await page
    .locator('.react-flow__node-agent')
    .filter({ has: page.locator('.node-title', { hasText: /^Reviewer$/ }) })
    .last()
    .locator('.node-title')
    .click()
  const inspector = page.getByRole('complementary', { name: 'Inspector' })
  await expect(inspector.getByText('Did', { exact: true })).toBeVisible()
  await expect(inspector.getByRole('group', { name: 'Given from memory' })).toHaveCount(0)

  await inspector.getByRole('button', { name: 'Close inspector' }).click()
  // A memory row opens the Memory page.
  await memoryNodes.last().click()
  await expect(page.getByRole('heading', { name: 'Memory', exact: true })).toBeVisible()
  await rail(page, 'Canvas').click()
  // The first turn, picked in the list, is drawn in its place: the Lead wrote the note.
  await openTurns(page)
  await turns.last().click()
  await expect(memoryNodes).toHaveText('memory1 written')

  // The file changes on disk: the line the fact rests on now says something else.
  writeFileSync(path.join(PROJECT_DIR, 'settings.txt'), '# settings\nThe service listens on port 9000.\n')
  await rail(page, 'Memory').click()
  await expect(fact).toContainText('source changed since noted: check again')
  await expect(fact).not.toContainText('source unchanged')
  // Looked at again, it shows the line as it reads now, and no "these are the same lines" (it changed).
  await fact.getByRole('button', { name: 'Look again' }).click()
  await expect(fact.getByRole('group', { name: 'settings.txt:2-2 as it reads now' })).toContainText('port 9000')
  await expect(fact.getByRole('button', { name: 'These are the same lines' })).toHaveCount(0)

  // Turn 3, on the same subject: nobody is given it. The turn has no memory node, and its
  // Reviewer no such section.
  await rail(page, 'Canvas').click()
  await page.getByLabel('Message', { exact: true }).fill('review the port of hello.py again')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The reviewer found no problems.')).toHaveCount(2, { timeout: 15_000 })
  // A turn of yours that starts is the one drawn, though the first turn was picked before:
  // its two agents, and no memory node. The two turns before it still have theirs.
  await openTurns(page)
  await expect(turns).toHaveCount(3)
  await expect(turns.first()).toHaveAttribute('aria-current', 'true')
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(2)
  await expect(memoryNodes).toHaveCount(0)
  await openTurns(page)
  await turns.nth(1).click()
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(2)
  await expect(memoryNodes).toHaveText(['memory1 fact given', 'memory1 fact given'])
  await openTurns(page)
  await turns.last().click()
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(1)
  await expect(memoryNodes).toHaveText('memory1 written')
  await openTurns(page)
  await turns.first().click()
  await expect(memoryNodes).toHaveCount(0)
  own = await openWindowOf(page, /^Reviewer$/)
  await expect(own.locator('.agent-report').getByText('Looks fine.')).toBeVisible() // its report, on top
  await expect(own.getByRole('group', { name: 'Given from memory' })).toHaveCount(0)
  await expect(inspector.getByRole('group', { name: 'Given from memory' })).toHaveCount(0)
  await own.getByRole('button', { name: 'Close agent window' }).click()

  // Undone in the chat, it is not deleted: it is under History (folded) and can be taken back.
  // (It also leaves the memory empty for the tests that run after this one in the same project.)
  await learned.getByRole('button', { name: 'Undo' }).click()
  await expect(learned).toContainText('undone')
  await rail(page, 'Memory').click()
  await expect(fact).toHaveCount(0)
  await page.locator('.memory-history > summary').click()
  const past = page
    .getByRole('region', { name: 'Removed / replaced' })
    .getByRole('article')
    .filter({ hasText: 'removed by you' })
  await expect(past).toContainText(FACT)
  await expect(past.getByRole('button', { name: 'Take back' })).toBeVisible()
})
