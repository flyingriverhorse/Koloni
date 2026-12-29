import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { contrasts, dropKnowledge, openFreshConversation, rail, say, shot } from './helpers'
import { holdLearning, letLearn } from './learn-gate.mjs'
import { PROJECT_DIR } from './paths.mjs'

// learn_source (0.2.4): a source asked for in the chat is learned while the chat goes on; its line says how it ends, See
// opens its card on Memory's Sources, and Undo takes it out again.
const TOPIC = 'Örnek fiyatları'
const DOCS = path.join(PROJECT_DIR, 'docs-ogren')

test.beforeEach(() => {
  holdLearning()
  mkdirSync(DOCS, { recursive: true })
  writeFileSync(path.join(DOCS, 'pay.md'), '# Prices\nTake a payment with `pay(amount)`.\n')
})
test.afterEach(async ({ request }) => {
  letLearn()
  await dropKnowledge(request, TOPIC)
  rmSync(DOCS, { recursive: true, force: true })
  rmSync(path.join(PROJECT_DIR, '.koloni', 'knowledge', 'ornek-fiyatlar'), { recursive: true, force: true })
})

for (const theme of ['light', 'dark'] as const)
  test(`a source asked for in the chat is learned beside it, opened from its line and undone (${theme})`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    await say(page, 'Learn our prices: docs-ogren', 'I am learning it. Ask me anything meanwhile.')
    // Its answer is over, and its line stands in sight, with Stop.
    const line = chat.locator('.msg[role=note]', { hasText: TOPIC })
    await expect(line).toContainText(`Learning ${TOPIC}`)
    await expect(line.getByRole('button', { name: /^Stop/ })).toBeVisible()
    await shot(chat, `learn-source-at-work-${theme}`)
    letLearn()
    // Learned: the line says so, and the Orchestrator goes on with no word of yours.
    await expect(line).toContainText(`Learned ${TOPIC}, 1 file`, { timeout: 20_000 })
    await expect(chat.getByText('I have read the prices:')).toBeVisible({ timeout: 20_000 })
    await expect(chat.getByText(`Learning ${TOPIC} ended`)).toBeVisible()
    await shot(chat, `learn-source-learned-${theme}`)
    const read = await line.evaluate(contrasts)
    expect(read.filter(piece => piece.ratio < 4.5)).toEqual([])
    // See: its cell chosen on Memory's Sources, its guide beside the comb.
    await line.getByRole('button', { name: 'See' }).click()
    const comb = page.getByRole('group', { name: 'What KOLONİ has learned' })
    const cell = comb.getByRole('button', { name: `${TOPIC}, 1 page, learned` })
    await expect(cell).toHaveAttribute('aria-pressed', 'true')
    await expect(cell).toBeInViewport()
    await expect(page.getByRole('article', { name: TOPIC }).getByText('takes a payment')).toBeVisible()
    await shot(page, `learn-source-seen-${theme}`)
    // Undo: gone from Sources, and the line says it.
    await rail(page, 'Canvas').click()
    await line.getByRole('button', { name: 'Undo' }).click()
    await expect(line).toContainText('· undone')
    await expect(line.getByRole('button')).toHaveCount(0)
    await rail(page, 'Memory').click()
    await page.getByRole('tab', { name: /^Sources/ }).click()
    await expect(comb).toBeVisible()
    await expect(cell).toHaveCount(0)
  })

test('a learning a chat started is stopped on Sources, and the chat’s line says so', async ({ page }) => {
  await openFreshConversation(page)
  await say(page, 'Learn our prices: docs-ogren', 'I am learning it. Ask me anything meanwhile.')
  await rail(page, 'Memory').click()
  await page.getByRole('tab', { name: /^Sources/ }).click()
  await page.getByRole('button', { name: `${TOPIC}, being read` }).click()
  const panel = page.getByRole('article', { name: TOPIC })
  await panel.getByRole('button', { name: 'Stop', exact: true }).click()
  await expect(panel.getByText('Stopped by you.')).toBeVisible()
  await expect(page.getByRole('button', { name: `${TOPIC}, not learned` })).toBeVisible()
  await expect(panel.getByRole('button', { name: 'Learn', exact: true })).toBeEnabled()
  await rail(page, 'Canvas').click()
  const line = page.getByRole('region', { name: 'Chat' }).locator('.msg[role=note]', { hasText: TOPIC })
  await expect(line).toContainText(`${TOPIC}: stopped by you`)
})
