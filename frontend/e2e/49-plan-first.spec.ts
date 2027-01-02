// Slice 49 in the browser: /plan turns Plan first on in the permission level's menu; a message
// then gets a plan card - who planned it, Edit, Approve, Reject with why - and a Plan node at
// the turn's start on the canvas. Approved as edited, the work turn carries the plan; turned
// down, nothing more runs. The card reads at 4.5 in both themes. And (0.1.11) a new chat starts with
// Plan first and the level Settings › How agents work › A new chat starts with says.
import { existsSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Locator, type Page } from './fixtures'
import { appSettings, contrasts, level, openFreshConversation, putAppBack, saveSettings, shot } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

async function reads(root: Locator, least: number) {
  const pieces = await root.evaluate(contrasts)
  expect(pieces.length).toBeGreaterThanOrEqual(least)
  expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
}

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: plan, edit and approve; plan and reject`, async ({ page }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    const box = chat.getByRole('textbox', { name: 'Message', exact: true })
    // (Plan first is a choice of the level's menu only: open it to see it.)
    const levelMenu = chat.getByRole('button', { name: /^Permission level:/ })
    const menu = chat.getByRole('dialog', { name: 'Permission level' })
    const planFirst = menu.getByRole('menuitemradio', { name: 'Plan first' })
    await expect(chat.getByRole('button', { name: /Plan first/ })).toHaveCount(0)
    await expect(levelMenu).not.toContainText('plan')
    await levelMenu.click()
    await expect(planFirst).not.toBeChecked()
    await page.keyboard.press('Escape')
    await box.fill('/plan')
    await page.keyboard.press('Enter')
    // On, the level's button says so: "Full auto · plan", named "Plan first on".
    // (0.2.0: no " · no checks" any more - After a change and the chat's switch are gone.)
    await expect(chat.getByRole('button', { name: /^Permission level: Full auto, Plan first on/ })).toHaveText(
      /^Full auto · plan$/,
    )
    await levelMenu.click()
    await expect(planFirst).toBeChecked()
    // (Plan first's row, and the switch of Full auto's judge - each reads.)
    await reads(menu.locator('button.level-row').filter({ hasText: 'Plan first' }), 1)
    await reads(menu.locator('label.level-row').filter({ hasText: 'Full auto’s judge' }), 1)
    await page.keyboard.press('Escape')
    await expect(menu).toBeHidden()
    // At 340 px the row keeps it on its one line, inside the chat.
    const narrow = await page.addStyleTag({ content: '.stage { --chat-w: 340px !important; }' })
    await expect.poll(async () => Math.round((await chat.boundingBox())!.width)).toBe(340)
    await expect(levelMenu).toHaveText(/^Full auto · plan$/)
    const row = await chat.locator('.composer-bar').evaluate(bar => {
      const edge = bar.getBoundingClientRect()
      return {
        height: Math.round(edge.height),
        past: [...bar.children].filter(c => c.getBoundingClientRect().right > edge.right + 1).map(c => c.className),
      }
    })
    expect(row.past).toEqual([])
    expect(row.height).toBeLessThanOrEqual(40)
    await narrow.evaluate(el => el.remove())

    await box.fill('what does hello.py print?')
    await chat.getByRole('button', { name: 'Send', exact: true }).click()
    const card = chat.locator('#ask-card .cmd-approval').filter({ hasText: 'Approve this plan?' })
    await expect(card).toBeVisible({ timeout: 20_000 })
    await expect(card).toContainText('PLAN: 1. Read hello.py.')
    await expect(chat.getByRole('tabpanel').locator('.cmd-approval')).toHaveCount(0)
    // (a provider an earlier spec gave the strongest tier writes it, if there is one)
    await expect(card).toContainText(/Planned by .+ · (the Strongest tier’s model|this conversation’s model)/)
    // at the turn's start on the canvas
    await expect(page.locator('.react-flow__node-plan')).toContainText('proposed')
    await reads(card, 4)
    if (process.env.KOLONI_SHOTS) await shot(page, `49-card-${theme}`)

    await card.getByRole('button', { name: 'Edit' }).click()
    const plan = card.getByRole('textbox', { name: 'Plan' })
    await expect(plan).toHaveValue('# PLAN: 1. Read hello.py. 2. Say what it prints.')
    await plan.fill('PLAN: 1. Read hello.py. 2. Say it in one line.')
    await card.getByRole('button', { name: 'Approve edited plan' }).click()
    await expect(chat.getByText('Plan approved: its work starts as a new answer.')).toBeVisible()
    // Your message says what you did; the plan as you approved it is folded in it.
    const go = chat.locator('.msg-user').last()
    await expect(go).toContainText('Approved the plan')
    const carriedOut = go.getByText('PLAN: 1. Read hello.py. 2. Say it in one line.')
    await expect(carriedOut).toBeHidden()
    await go.getByText('The plan', { exact: true }).click()
    await expect(carriedOut).toBeVisible()
    await expect(chat.getByText('Done, as the approved plan said.')).toBeVisible({ timeout: 20_000 })
    // the work turn shows the plan it carries out, over its Lead; a click opens it in the panel
    const carried = page.locator('.react-flow__node-plan[data-id^="planned:"]')
    await expect(carried).toContainText('approved')
    // with its dashed line straight down to the Lead (drawn only if both its ends are there)
    await expect(page.locator('.react-flow__edge-straight[data-id^="planned:"]')).toHaveCount(1)
    await carried.click()
    await expect(page.getByText('Plan · approved')).toBeVisible()

    // another message plans again; turned down, it says why and nothing more runs
    await box.fill('and check.py?')
    await chat.getByRole('button', { name: 'Send', exact: true }).click()
    const next = chat.locator('#ask-card .cmd-approval').filter({ hasText: 'Approve this plan?' })
    await expect(next).toBeVisible({ timeout: 20_000 })
    await next.getByRole('button', { name: 'Reject' }).click()
    await expect(next.getByRole('textbox', { name: 'Why not (optional)' })).toBeFocused()
    await page.keyboard.type('not now')
    await next.getByRole('button', { name: 'Reject plan' }).click()
    await expect(chat.getByText('Plan rejected: not now')).toBeVisible()
    await expect(chat.getByText('Done, as the approved plan said.')).toHaveCount(1)
  })

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: a plan approved step by step - one left out, one added, by keyboard`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    const box = chat.getByRole('textbox', { name: 'Message', exact: true })
    await box.fill('/plan')
    await page.keyboard.press('Enter')
    await expect(chat.getByRole('button', { name: /^Permission level: Full auto, Plan first on/ })).toBeVisible()
    await box.fill('plan a dark mode')
    await chat.getByRole('button', { name: 'Send', exact: true }).click()
    const card = chat.locator('#ask-card .cmd-approval').filter({ hasText: 'Approve this plan?' })
    await expect(card.getByRole('checkbox')).toHaveCount(4, { timeout: 20_000 })
    await expect(chat.getByText('Read the settings page')).toHaveCount(1)
    await card.getByRole('checkbox', { name: /^Check it in the browser/ }).focus()
    await page.keyboard.press('Space')
    await expect(card.getByRole('button', { name: 'Approve 3 of 4 steps' })).toBeVisible()
    await card.getByRole('textbox', { name: 'Add to the plan' }).fill('look at the phone too')
    await page.keyboard.press('Enter')
    await expect(card.getByRole('checkbox', { name: /^look at the phone too/ })).toBeChecked()
    await reads(card, 8)
    if (process.env.KOLONI_SHOTS) {
      await shot(page, `plan-steps-${theme}`)
      const narrow = await page.addStyleTag({ content: '.stage { --chat-w: 420px !important; }' })
      await shot(chat, `plan-steps-${theme}-420`)
      await narrow.evaluate(el => el.remove())
    }
    await card.getByRole('button', { name: 'Approve 4 of 5 steps' }).click()
    await expect(chat.getByText('Approved the plan: 4 of 5 steps')).toBeVisible()
    if (process.env.KOLONI_SHOTS) await shot(chat, `plan-approved-${theme}`)
    await expect(
      chat.getByText('Done, without "4. Check it in the browser — 420 px and wide", and with "look at the phone too".'),
    ).toBeVisible({ timeout: 20_000 })
    // KOLONİ listed its steps itself: the stand-in never calls update_plan, so none is ticked.
    const steps = chat.locator('.step-list')
    await steps.getByText('0 of 4 steps ticked').click()
    await expect(steps.getByRole('listitem')).toHaveCount(4)
    await expect(steps.getByRole('listitem').last()).toContainText('look at the phone too')
    if (process.env.KOLONI_SHOTS) await shot(chat, `plan-listed-${theme}`)
  })

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: asked for in words, a plan waits on the same card, and a talk turns Spec and plan on`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    const box = chat.getByRole('textbox', { name: 'Message', exact: true })
    await expect(chat.getByRole('button', { name: /^Permission level: Full auto$/ })).toBeVisible()
    await box.fill('add a dark mode, but show me a plan first')
    await page.keyboard.press('Enter')
    const card = chat.locator('#ask-card .cmd-approval').filter({ hasText: 'Approve this plan?' })
    await expect(card.getByRole('button', { name: 'Approve' })).toBeVisible({ timeout: 20_000 })
    await expect(card.getByRole('checkbox')).toHaveCount(2)
    await expect(chat.getByText('You will have a dark page for the evenings.')).toBeVisible()
    // (its steps once: as boxes, not in the text above them too)
    await expect(card.locator('.markdown ol')).toHaveCount(0)
    const risk = chat.getByText('The Coder, in theme.ts. Risk: none, no other page changes.')
    await expect(risk).toBeHidden()
    await chat.getByText('Details', { exact: true }).click()
    await expect(risk).toBeVisible()
    await chat.getByText('Details', { exact: true }).click()
    await expect(page.locator('.react-flow__node-plan')).toContainText('proposed')
    await reads(card, 4)
    if (process.env.KOLONI_SHOTS) {
      await shot(page, `plan-by-words-${theme}`)
      const narrow = await page.addStyleTag({ content: '.stage { --chat-w: 420px !important; }' })
      await shot(chat, `plan-by-words-${theme}-420`)
      await narrow.evaluate(el => el.remove())
    }
    await card.getByRole('button', { name: 'Approve' }).click()
    await expect(chat.getByText('Plan approved: its work starts as a new answer.')).toBeVisible()
    await expect(chat.getByText('Done, as the approved plan said.')).toBeVisible({ timeout: 20_000 })

    await box.fill('let us design the dark mode first')
    await chat.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(chat.getByText('Who is it for?')).toBeVisible({ timeout: 20_000 })
    await expect(chat.getByRole('button', { name: /^Permission level: Full auto/ })).toHaveText(/^Full auto · spec$/)
  })

test('Open wide follows a plan beside the chat and the Chat tab brings its card back on a phone', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  const box = chat.getByRole('textbox', { name: 'Message', exact: true })
  await box.fill('/plan')
  await box.press('Enter')
  await expect(chat.getByRole('button', { name: /^Permission level: Full auto, Plan first on/ })).toBeVisible()
  await box.fill('plan a dark mode')
  await chat.getByRole('button', { name: 'Send', exact: true }).click()
  const card = chat.locator('#ask-card .cmd-approval').filter({ hasText: 'Approve this plan?' })
  await expect(card.getByRole('checkbox')).toHaveCount(4, { timeout: 20_000 })
  await card.getByRole('button', { name: 'Open wide' }).click()
  const tabs = page.getByRole('tablist', { name: 'Canvas, Workspace and open files' })
  await expect(tabs.getByRole('tab', { name: 'Plan' })).toBeFocused()
  const wide = page.getByRole('region', { name: 'Workspace' })
  await expect(wide).toContainText('Read the settings page')
  await card.getByRole('checkbox', { name: /^Check it in the browser/ }).uncheck()
  await expect(wide).not.toContainText('Check it in the browser')
  await card.getByRole('button', { name: 'Edit' }).click()
  await card.getByRole('textbox', { name: 'Plan' }).fill('# Check both themes')
  await expect(wide.getByRole('heading', { name: 'Check both themes' })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 800 })
  await expect(chat).toBeHidden()
  await tabs.getByRole('tab', { name: 'Chat', exact: true }).click()
  await expect(card.getByRole('textbox', { name: 'Plan' })).toHaveValue('# Check both themes')
  const held = chat.locator('#ask-card')
  const height = (await chat.boundingBox())!.height
  expect((await held.boundingBox())!.height).toBeLessThanOrEqual(height * 0.45 + 1)
  expect(await held.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await expect(card.getByRole('button', { name: 'Approve edited plan' })).toBeInViewport({ ratio: 1 })
  await held.getByRole('button', { name: 'Fold the card' }).click()
  const line = chat.getByRole('tabpanel').getByRole('button', { name: /Approve this plan/ })
  await line.press('Enter')
  await expect(card.getByRole('textbox', { name: 'Plan' })).toBeFocused()
  await expect(wide).toBeHidden()
})

test('/spec and a job: a question, the design on the card, anew for a word more, and its document once approved', async ({
  page,
}) => {
  const specs = path.join(PROJECT_DIR, '.koloni', 'specs')
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  const box = chat.getByRole('textbox', { name: 'Message', exact: true })
  await box.fill('/spec a night mode for the shop')
  await page.keyboard.press('Enter')
  await expect(chat.getByText('When shall it be dark? I would say in the evenings.')).toBeVisible({ timeout: 20_000 })
  await expect(chat.getByRole('button', { name: /^Permission level: Full auto/ })).toHaveText(/^Full auto · spec$/)
  const card = chat.locator('#ask-card .cmd-approval').filter({ hasText: 'Approve this design?' })
  for (const words of ['for the evenings, name it night', 'for the evenings, name it night, also a sound']) {
    await box.fill(words)
    await chat.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(card.getByRole('checkbox')).toHaveCount(2, { timeout: 20_000 })
  }
  // (The first card satisfies the second go's count too: this waits for the second answer.)
  await expect(chat.getByText('A newer one took this design’s place.')).toBeVisible({ timeout: 20_000 })
  expect(existsSync(specs)).toBe(false)
  await reads(card, 4)
  if (process.env.KOLONI_SHOTS) await shot(page, 'design-card')
  await card.getByRole('checkbox', { name: /^Add a switch/ }).uncheck()
  await card.getByRole('button', { name: 'Approve 1 of 2 steps' }).click()
  await expect(chat.getByText('Approved the design: 1 of 2 steps')).toBeVisible()
  await expect(
    chat.getByText(/The approved design is in the project: \.koloni\/specs\/.+-night-mode-for-the-shop\.md/),
  ).toBeVisible()
  await expect(chat.getByText('Done, as the approved plan said.')).toBeVisible({ timeout: 20_000 })
  const [name] = readdirSync(specs)
  const kept = readFileSync(path.join(specs, name), 'utf8')
  rmSync(specs, { recursive: true })
  expect(kept).toContain('- [ ] 1. Add the night colours\n- ~~2. Add a switch~~\n')
  expect(kept).toContain('1. The switch turns it on, with a sound')
})

/** A new chat as the user starts one: Chats › New chat (in the open chat's folder), back on the canvas. */
async function newChat(page: Page) {
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Chats', exact: true }).click()
  await page.getByRole('button', { name: 'New chat', exact: true }).click()
}

test.describe('A new chat starts with (Settings, 0.1.11)', () => {
  test.afterAll(async ({ request }) => putAppBack(request))

  test('a new chat starts with Plan first as Settings say, at Full auto; the chat open before keeps its own, and a chat changes only itself', async ({
    page,
  }) => {
    await openFreshConversation(page)
    const section = await appSettings(page, 'How agents work')
    await expect(section.getByRole('heading', { name: 'A new chat starts with' })).toBeVisible()
    // (0.2.1: Full auto and Full access - the level row, at Full auto as it comes)
    await expect(section.getByRole('radio', { name: 'Full auto' })).toBeChecked()
    await section.getByRole('radio', { name: 'Plan first' }).click()
    await saveSettings(page)
    const chat = page.getByRole('region', { name: 'Chat' })
    // (made before: it keeps its own - Plan first off)
    await expect(chat.getByRole('button', { name: /^Permission level: Full auto$/ })).toBeVisible()
    await newChat(page)
    const started = chat.getByRole('button', { name: /^Permission level: Full auto, Plan first on/ })
    await expect(started).toBeVisible()
    // (a chat's own change is that chat's: the next new chat starts as Settings say)
    await level(page, 'full_auto')
    await newChat(page)
    await expect(started).toBeVisible()
  })
})
