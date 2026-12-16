import { mkdirSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test } from './fixtures'
import {
  askBeforeOpening,
  contrasts,
  openFreshConversation,
  rail,
  saveSettings,
  appSettings,
  putAppBack,
} from './helpers'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// K-vekil-karar: while you're away, the Lead answers what it safely can. The setting is turned on in the chat's
// settings; a Coder is to be opened, and then asks which greeting: the Lead (the fake model) decides both, each with
// a reason: the chat says so in one line, and Ready for you's Decided for you lists them - OK on the one that cannot be
// undone, Change on the Coder's while it is still at work. Nothing leaves the machine.
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', 'vk-shots')

for (const theme of ['light', 'dark'] as const) {
  test(`the Lead decides for you while you are away, and you look when you are back (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    const id = await openFreshConversation(page, { leadWrites: false })
    mkdirSync(SHOTS, { recursive: true })

    // The setting: every chat's, in Settings › When you’re asked, with the minutes before the Lead answers (0: at once).
    const settings = await appSettings(page, 'When you’re asked')
    await expect(settings.getByLabel('When you’re away')).toHaveValue('waits')
    await settings.getByLabel('When you’re away').selectOption('lead')
    await settings.getByLabel('Minutes before the Orchestrator answers').fill('0')
    await settings.screenshot({ path: path.join(SHOTS, `setting-${theme}.png`) })
    await saveSettings(page, 'When you’re asked')
    await expect.poll(async () => (await (await request.get('/api/settings')).json()).when_away).toBe('lead')
    // (0.2.0: Ask when it matters opens a Coder on its role's model unasked - every opening is asked here.)
    await askBeforeOpening(page)

    // A Coder to open (asked: Always ask), then its question: both the Lead's to answer.
    await page.getByLabel('Message', { exact: true }).fill('vk: greet while I am away')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    // (To look at, not waiting: the chat says it beside its tabs - the top bar has no pill for it since 0.1.11, and
    // nothing of this chat waits: the line goes to Ready for you's page.)
    // (K1: the project's count - other chats of the project may have theirs - read with its board, every 5 s)
    await expect(page.locator('.ready-pill')).toHaveCount(0)
    // (0.1.11: beside the chat's tabs, "N decided for you" - the sentence its title and its description)
    const decidedChip = chat.locator('.chat-top').getByRole('button', { name: /^\d+ decided for you$/ })
    await expect(decidedChip).toHaveAccessibleDescription(
      /^\d+ things were decided for you in this project\. Open in Ready for you$/,
      { timeout: 20_000 },
    )
    await expect(decidedChip).toHaveAttribute(
      'title',
      /^\d+ things were decided for you in this project\. Open in Ready for you$/,
    )
    await decidedChip.click()

    // Ready for you: its Decided for you, in view - the two rows, with who, why and what can still be done.
    const decided = page.getByRole('region', { name: /^Decided for you/ })
    await expect(decided).toBeFocused()
    const rows = decided.getByRole('listitem')
    const opening = rows.filter({ hasText: 'Open Coder for this task?' }).first()
    const greeting = rows.filter({ hasText: 'Which greeting should I use?' }).first()
    await expect(opening).toContainText('Opened a sub-agent')
    await expect(opening.locator('.decision-who')).toHaveText('Orchestrator')
    await expect(opening.locator('.decision-why')).toHaveText('It is the first choice, and nothing asks for another.')
    await expect(opening).toContainText("can't be undone: the agent was opened")
    await expect(greeting).toContainText('Answered a question for you')
    await expect(greeting).toContainText('→ hello')
    await decided.screenshot({ path: path.join(SHOTS, `decided-${theme}.png`) })
    expect((await decided.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

    // Change, while the Coder still works: your choice goes to it, and the Orchestrator's word leaves the log.
    await greeting.getByRole('button', { name: 'Change → hey' }).click()
    await expect(decided.getByRole('status')).toHaveText('Sent to the agent that asked, while it works')
    await expect(rows.filter({ hasText: 'Which greeting should I use?' })).toHaveCount(0)
    // OK: it stays, seen.
    await opening.getByRole('button', { name: 'OK' }).click()
    await expect(opening.getByRole('button', { name: 'OK' })).toHaveCount(0)
    await expect(opening.locator('.decision-unseen')).toHaveCount(0)
    await rail(page, 'Canvas').click()
    await expect(chat.getByText('The Coder went with your hey.')).toBeVisible({ timeout: 20_000 })
  })
}
