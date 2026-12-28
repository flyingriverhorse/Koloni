import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import type { Locator, Page } from '@playwright/test'
import { expect, test } from './fixtures'
import { agentFold, branchOf, contrasts, discard, openFreshConversation, repoProject, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// 0.2.0: each Coder works on a git branch of its own, in a project that is a repository.
let root = ''
test.beforeEach(() => {
  root = repoProject('19c')
})

/** Two Coders on branches of their own: the quick one's card waits; the other has written alpha.txt and is at work. */
async function twoCoders(page: Page) {
  const cid = await openFreshConversation(page, { root })
  const chat = page.getByRole('region', { name: 'Chat' })
  await expect(page.getByRole('button', { name: /^Permission level:/ })).toBeAttached() // (the chat's level: there with a chat)
  await page.getByLabel('Message', { exact: true }).fill('two coders in their own copies')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText(`Merge ${await branchOf(page, cid, 'Coder 2')} into main? · 1 file`)).toBeVisible({
    timeout: 15_000,
  })
  await expect(
    page.locator('.react-flow__node-agent').filter({ has: page.locator('.node-title', { hasText: /^Coder$/ }) }),
  ).toContainText('1 file')
  return { chat, cid }
}

/** The Coder's card, once its work waits: its Merge refused while your own alpha.txt is in the way. */
async function inTheWay(page: Page) {
  const { chat, cid } = await twoCoders(page)
  // (Each Merge on its own card: under load both cards can stand at once - Coder 2's merge not over yet.)
  const merge = async (agent: string) =>
    chat
      .locator('.cmd-approval', { hasText: `Merge ${await branchOf(page, cid, agent)} into main?` })
      .getByRole('button', { name: 'Merge', exact: true })
      .click()
  await merge('Coder 2') // (nothing in its way)
  const card = chat.getByText(`Merge ${await branchOf(page, cid, 'Coder')} into main? · 1 file`)
  await expect(card).toBeVisible({ timeout: 20_000 })
  // While the card waits, the same file appears in the project by the user's own hand.
  writeFileSync(path.join(root, 'alpha.txt'), 'mine\n')
  await merge('Coder')
  const why = chat.getByText(/not committed: alpha\.txt/)
  await expect(why).toBeVisible({ timeout: 15_000 })
  expect(readFileSync(path.join(root, 'alpha.txt'), 'utf8')).toBe('mine\n')
  return { chat, why }
}

/**
 * Discard the card, and wait until it is gone. The turn's DONE was there before the click: waiting for it let the test
 * end with the discard still under way, and the next test makes this repository anew - the card's branch gone, a card
 * left waiting that nothing can discard later (k-disa-aktar's clean-up was refused for it: "git does not say what
 * koloni/coder-… holds now").
 */
async function discarded(chat: Locator) {
  await discard(chat)
  await expect(chat.getByRole('button', { name: 'Discard' })).toHaveCount(0, { timeout: 15_000 })
}

test('a file of yours where the branch makes one is not written over: Merge says so, and Discard leaves yours', async ({
  page,
}) => {
  const { chat } = await inTheWay(page)
  await shot(page, '19c-card-with-a-conflict')
  await discarded(chat)
  await expect(page.locator('[data-run="completed"]')).toBeVisible({ timeout: 15_000 })
  expect(readFileSync(path.join(root, 'alpha.txt'), 'utf8')).toBe('mine\n')
})

for (const theme of ['light', 'dark'] as const) {
  test(`B-56 (${theme}): a file that appeared since the card was made is not written over - Merge takes nothing and says why, readable`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const { chat, why } = await inTheWay(page)
    expect((await why.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `19c-changed-since-you-looked-${theme}`)
    await discarded(chat)
  })

  test(`K-dikkat-satiri (${theme}): a large file the agent wrote is worth a look - the card says why and which file, no score`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const cid = await openFreshConversation(page, { root })
    const chat = page.getByRole('region', { name: 'Chat' })
    await expect(page.getByRole('button', { name: /^Permission level:/ })).toBeAttached() // (the chat's level: there with a chat)
    await page.getByLabel('Message', { exact: true }).fill('a coder on the large file')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(chat.getByText(`Merge ${await branchOf(page, cid, 'Coder')} into main? · 1 file`)).toBeVisible({
      timeout: 15_000,
    })
    const look = chat.getByRole('note', { name: 'Worth a look' })
    await expect(look).toHaveText('Worth a look over 300 lines: big.txt')
    expect((await look.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `19c-worth-a-look-${theme}`)
    await discarded(chat)
    await expect(page.locator('[data-run="completed"]')).toBeVisible({ timeout: 15_000 })
  })
}

test('Stop keeps the work: what each Coder changed is committed on its branch and waits on its card', async ({
  page,
}) => {
  const { chat, cid } = await twoCoders(page)
  await page.getByRole('button', { name: 'Stop', exact: true }).click()
  await expect(page.locator('[data-run="cancelled"]')).toBeVisible({ timeout: 15_000 })
  const branch = await branchOf(page, cid, 'Coder')
  const held = chat.locator('#ask-card')
  await expect(held.getByText('1 of 2')).toBeVisible({ timeout: 15_000 })
  await chat
    .getByRole('tabpanel')
    .getByRole('button', { name: `Merge ${branch}? · waits for you` })
    .click()
  await expect(held.getByText(`Merge ${branch} into main? · 1 file`)).toBeVisible({
    timeout: 15_000,
  })
  await chat.getByRole('button', { name: /^Coder Write alpha\.txt/ }).click()
  const inspector = page.getByRole('complementary', { name: 'Inspector' })
  await expect(agentFold(inspector, 'Changes').locator('.chat-change', { hasText: 'alpha.txt' })).toBeVisible()
  await page.waitForTimeout(400) // the canvas moves its view over a fifth of a second
  await shot(page, '19c-kept')
  // Leave nothing waiting for the specs after this one: Discard each.
  await discard(held)
  await expect(held.getByRole('button', { name: 'Next card' })).toHaveCount(0, { timeout: 15_000 })
  await discard(held)
  await expect(held).toHaveCount(0, { timeout: 15_000 })
})

for (const theme of ['light', 'dark'] as const)
  test(`K48 (${theme}): work goes in beside your uncommitted change with no commit, and Undo gives your file back`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const git = (...args: string[]) => execFileSync('git', args, { cwd: root, encoding: 'utf8' })
    const big = () => readFileSync(path.join(root, 'big.txt'), 'utf8')
    // Your own file, not committed: the Coder's branch begins with it in, and a merge waits for it.
    writeFileSync(path.join(root, 'big.txt'), 'mine\n')
    const head = git('rev-parse', 'HEAD')
    const cid = await openFreshConversation(page, { root })
    const chat = page.getByRole('region', { name: 'Chat' })
    await expect(page.getByRole('button', { name: /^Permission level:/ })).toBeAttached() // (the chat's level: there with a chat)
    await page.getByLabel('Message', { exact: true }).fill('a coder on the large file')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(chat.getByText(`Merge ${await branchOf(page, cid, 'Coder')} into main? · 1 file`)).toBeVisible({
      timeout: 15_000,
    })
    await expect(page.locator('[data-run="completed"]')).toBeVisible({ timeout: 15_000 })
    const why = chat.getByRole('note', { name: 'Not merged yet' })
    await expect(why).toContainText('or press Put in uncommitted')
    expect((await why.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `k48-offered-${theme}`)
    await chat.getByRole('button', { name: 'Put in uncommitted' }).click()

    const put = chat.getByRole('group', { name: "Coder's changes, put in uncommitted" })
    await expect(put).toBeVisible({ timeout: 15_000 })
    expect(big()).toBe('line\n'.repeat(301))
    expect(git('rev-parse', 'HEAD')).toBe(head)
    expect(git('status', '--porcelain', '--', 'big.txt')).toBe('?? big.txt\n')
    expect((await put.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `k48-put-in-${theme}`)

    // The record is KOLONİ's, not the page's.
    await page.reload()
    const undo = chat.getByRole('button', { name: 'Undo', exact: true })
    // Saved over since: refused, and the folder it names is read whole in the chat's width.
    writeFileSync(path.join(root, 'big.txt'), 'saved since\n')
    await undo.click()
    const refused = chat.getByRole('alert')
    await expect(refused).toContainText('held before is in', { timeout: 15_000 })
    expect(await refused.evaluate(one => one.scrollWidth - one.clientWidth)).toBeLessThanOrEqual(0)
    await shot(page, `k48-undo-refused-${theme}`)
    writeFileSync(path.join(root, 'big.txt'), 'line\n'.repeat(301))
    await undo.click()
    await expect(chat.getByRole('note', { name: 'Taken back out' })).toBeVisible({ timeout: 15_000 })
    expect(big()).toBe('mine\n')
    await shot(page, `k48-undone-${theme}`)
    // K38: Discard asks once more, on the card; "Keep it" keeps it.
    await chat.getByRole('button', { name: 'Discard', exact: true }).click()
    const sure = chat.getByRole('alertdialog')
    await expect(sure).toContainText("Discard Coder's work? It is nowhere else, and cannot be brought back.")
    expect((await sure.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `k38-discard-asks-${theme}`)
    await sure.getByRole('button', { name: 'Keep it' }).click()
    await discarded(chat)
    expect(big()).toBe('mine\n')
  })
