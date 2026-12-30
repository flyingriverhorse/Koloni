// 0.2.4: an approved plan is drawn on the Canvas as a map of its steps - what waits for what, who is at work, what
// changed on the way, what a review sent back, and how it is known that all of it is done. At each stage, from a phone's
// 390 px to 1440, no box lies on another, no line runs through one, and the page has no sideways scroll; every word reads
// at 4.5.
import { mkdtempSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import { OWN, answerAsk, contrasts, messageBox, middleTabs, openFreshConversation, putAppBack, shot } from './helpers'
import { PAGES, letMapOn } from './plan-map.mjs'

test.use({ viewport: { width: 1440, height: 900 } })
test.afterAll(async ({ request }) => putAppBack(request))

/** What lies on what: two boxes, or what a findings line says and a box or another's words, or a line and a box that is at
 *  neither of its ends. */
const tangles = (page: Page) =>
  page.locator('.canvas-flow').evaluate(flow => {
    const boxes = [...flow.querySelectorAll('.react-flow__node')].map(el => ({
      id: el.getAttribute('data-id')!,
      at: el.getBoundingClientRect(),
    }))
    const words = [...flow.querySelectorAll('.edge-arc')].map(el => ({
      id: `"${el.textContent}"`,
      at: el.getBoundingClientRect(),
    }))
    const found: string[] = []
    const all = [...boxes, ...words]
    for (const [i, a] of all.entries())
      for (const b of all.slice(i + 1))
        if (a.at.left < b.at.right && b.at.left < a.at.right && a.at.top < b.at.bottom && b.at.top < a.at.bottom)
          found.push(`${a.id} on ${b.id}`)
    for (const edge of flow.querySelectorAll('.react-flow__edge')) {
      const line = edge.querySelector<SVGPathElement>('.react-flow__edge-path')!
      const matrix = line.getScreenCTM()!
      const long = line.getTotalLength()
      for (let far = 4; far < long - 4; far += 4) {
        const { x, y } = line.getPointAtLength(far).matrixTransform(matrix)
        const hit = boxes.find(({ at }) => x > at.left + 2 && x < at.right - 2 && y > at.top + 2 && y < at.bottom - 2)
        if (hit) {
          found.push(`${edge.getAttribute('data-id')} through ${hit.id}`)
          break
        }
      }
    }
    return found
  })

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: an approved plan at work, changed, sent back and done`, async ({ page }) => {
    test.setTimeout(150_000)
    letMapOn(0)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await openFreshConversation(page, { root: mkdtempSync(path.join(os.tmpdir(), 'koloni-map-')) })
    // (Seven agents work on it.)
    expect((await page.request.patch('/api/settings', { headers: OWN, data: { spawn_max_agents: 9 } })).ok()).toBe(true)
    const chat = page.getByRole('region', { name: 'Chat' })
    const canvas = page.locator('.canvas-flow')
    const step = (n: number) => canvas.locator(`.react-flow__node-step[data-id$=":${n}"]`)
    const lead = canvas.locator('.react-flow__node-agent')
    const goal = canvas.locator('.react-flow__node-goal')
    /** It stands well, at each width. */
    const stands = async (name: string) => {
      for (const width of [390, 700, 960, 1440]) {
        await page.setViewportSize({ width, height: 900 })
        // (This narrow the chat and the Canvas are a tab each, once the page has seen how narrow it is.)
        if (width < 800) {
          await expect(middleTabs(page).getByRole('tab', { name: 'Chat', exact: true })).toBeVisible()
          await middleTabs(page).getByRole('tab', { name: 'Canvas', exact: true }).click()
        }
        await expect(canvas).toBeVisible()
        await expect.poll(() => tangles(page), { timeout: 10_000 }).toEqual([])
        expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
        // Where one step has room, your message stands over the Orchestrator, and the view is on a step at work - all of
        // it on the page -, else on your message.
        if (width === 390)
          await expect
            .poll(() =>
              canvas.evaluate(flow => {
                const at = (what: string) => [...flow.querySelectorAll(what)].map(el => el.getBoundingClientRect())
                const [lane, you, lead] = [flow.getBoundingClientRect()].concat(
                  at('.react-flow__node-request, .react-flow__node-agent'),
                )
                const work = at('.plan-step-run')
                const seen = (work.length ? work : [you]).some(one => one.left >= lane.left && one.right <= lane.right)
                return seen && you.bottom < lead.top
              }),
            )
            .toBe(true)
        // (It is never drawn too small to read by itself.)
        const zoom = () =>
          canvas.locator('.react-flow__viewport').evaluate(el => new DOMMatrix(getComputedStyle(el).transform).a)
        await expect.poll(zoom).toBeGreaterThanOrEqual(0.549)
        if (process.env.KOLONI_SHOTS) {
          await page.waitForTimeout(500) // (the view is on its way)
          await shot(page, `plan-map-${name}-${theme}-${width}`)
        }
      }
      const pieces = (
        await Promise.all((await canvas.locator('.plan-step, .plan-goal').all()).map(one => one.evaluate(contrasts)))
      ).flat()
      expect(pieces.length).toBeGreaterThan(10)
      expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
    }

    await messageBox(page).fill('Let customers keep a delivery address, but show me a plan first')
    await messageBox(page).press('Enter')
    const card = chat.locator('.cmd-approval').filter({ hasText: 'Approve this plan?' })
    await card.getByRole('button', { name: /^Approve/ }).click({ timeout: 20_000 })

    // Approved: six steps, none begun, and no agent drawn for any.
    await expect(step(5)).toContainText('For the Orchestrator, after 2, 3 and 4', { timeout: 20_000 })
    await expect(canvas.locator('.react-flow__node-step')).toHaveCount(6)
    await expect(lead).toHaveCount(1)
    await expect(lead).toContainText('6 steps, none started')
    await expect(step(1)).toContainText('For a Coder')
    await expect(step(2)).toContainText('For a Coder, after 1')
    await expect(canvas.locator('.step-agent')).toHaveCount(0)
    await expect(canvas.locator('.react-flow__node-plan')).toHaveCount(0)
    await expect(goal).toContainText('It is done when', { timeout: 20_000 }) // (it comes with the Orchestrator's own list)
    await stands('approved')

    // At work: one done, three agents on the three that waited for it.
    letMapOn(1)
    await expect(lead).toContainText('1 of 6 done, 3 at work', { timeout: 30_000 })
    await expect(step(1)).toContainText('1 file, +142 −0')
    const named = step(3).locator('.step-agent b')
    await expect(named).toHaveText(/^Coder \d$/)
    const coder = await named.innerText()
    await expect(canvas.locator('.plan-step-run')).toHaveCount(3)
    await stands('work')
    await goal.click()
    await step(3).locator('.plan-step').click()
    const side = page.getByRole('complementary', { name: '3. Pick one at the checkout' })
    await expect(side).toContainText(coder)
    await side.getByRole('button', { name: `Open ${coder}` }).click()
    await expect(side).toBeHidden()
    const inspector = page.getByRole('complementary', { name: 'Inspector' })
    await expect(inspector).toContainText(coder)
    await inspector.getByRole('button', { name: 'Close inspector' }).click()

    // Changed: a step left out, one added, one that asks.
    letMapOn(3)
    await expect(step(3)).toContainText('Asks: May a guest keep one?', { timeout: 30_000 })
    await expect(step(2)).toContainText('Left out: My account has such a page')
    await expect(step(7)).toContainText('For a Coder, after 3. Added on the way')
    // The one that step 4's Coder opened hangs under that Coder, a little further in.
    const crew = step(4).locator('.step-agent')
    await expect(crew.nth(1)).toContainText(/Tester.*The receipt holds/, { timeout: 20_000 })
    // (Both at once: the view may be on its way.)
    const [over, under] = await crew.evaluateAll(all => all.map(one => one.getBoundingClientRect().toJSON() as DOMRect))
    expect(under.top).toBeGreaterThan(over.bottom)
    expect(under.left).toBeGreaterThan(over.left + 10)
    // What the agent of step 4 made is in the step's panel: no card on the map.
    await expect(canvas.locator('.react-flow__node-shared')).toHaveCount(0)
    await step(4).locator('.plan-step').click()
    const made = page.getByRole('complementary', { name: /^4\. / })
    await expect(made.locator('.step-noted')).toContainText('receipt.html', { timeout: 20_000 })
    await page.keyboard.press('Escape')
    await expect(lead).toContainText('2 of 6 done, 1 waits for you')
    await stands('changed')

    // Sent back: the review found two things on a step that was done.
    letMapOn(4)
    await answerAsk(chat, 'Yes')
    await expect(step(4)).toContainText('Second round: mends 2 findings', { timeout: 30_000 })
    await expect(step(6)).toContainText('Looks again after 4')
    await expect(canvas.locator('.edge-arc')).toHaveText('2 findings')
    await expect(canvas.locator('.react-flow__edge.edge-findings')).toHaveCount(1)
    await stands('back')

    // Turned to the right it is the same map, lying down; and the timeline still opens under it.
    await page.getByRole('button', { name: 'Draw the work to the right' }).click()
    await expect.poll(() => tangles(page), { timeout: 10_000 }).toEqual([])
    if (process.env.KOLONI_SHOTS) await shot(page, `plan-map-right-${theme}`)
    await page.getByRole('button', { name: 'Draw the work down' }).click()
    await page.getByRole('button', { name: 'Timeline' }).click()
    await expect(page.locator('#timeline')).toBeVisible()
    await page.getByRole('button', { name: 'Close timeline' }).click()

    // Done: what showed each point, and the one nobody tried.
    letMapOn(6)
    await expect(lead).toContainText(/All 6 done, in /, { timeout: 30_000 })
    await expect(step(4)).toContainText('Second round')
    await expect(step(6)).toContainText('Looked 2 times: 2 findings, then none')
    // What went back stays, quiet; and the one that looked says both its looks.
    await expect(canvas.locator('.react-flow__edge.edge-past')).toHaveCount(1)
    await expect(canvas.locator('.edge-arc')).toHaveText('2 findings')
    await expect(goal).toContainText('Up to five are kept')
    await expect(goal.locator('.plan-met .plan-shown').first()).toHaveText('5 tests')
    await expect(goal.locator('.plan-unmet')).toContainText('It fits a phone')
    await expect(goal.locator('.plan-unmet .plan-shown')).toHaveText('not tried on a phone')
    await stands('done')
    // All of it is on record: the same after a reload.
    await page.reload()
    await middleTabs(page).getByRole('tab', { name: 'Canvas' }).click()
    await expect(lead).toContainText(/All 6 done, in /)
    await expect(step(2)).toContainText('Left out')
  })

test('a plan is drawn before your yes, and its work in the same place after it', async ({ page }) => {
  test.setTimeout(80_000)
  letMapOn(0)
  await page.addInitScript(() => localStorage.setItem('koloni-theme', localStorage.getItem('koloni-theme') ?? 'light'))
  await openFreshConversation(page, { root: mkdtempSync(path.join(os.tmpdir(), 'koloni-before-')) })
  const chat = page.getByRole('region', { name: 'Chat' })
  const canvas = page.locator('.canvas-flow')
  const step = (n: number) => canvas.locator(`.react-flow__node-step[data-id$=":${n}"]`)
  const lead = canvas.locator('.react-flow__node-agent')
  const looks = async (name: string) => {
    await expect.poll(() => tangles(page), { timeout: 10_000 }).toEqual([])
    const pieces = (
      await Promise.all((await canvas.locator('.plan-step').all()).map(one => one.evaluate(contrasts)))
    ).flat()
    expect(pieces.length).toBeGreaterThan(10)
    expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
    if (!process.env.KOLONI_SHOTS) return
    await page.waitForTimeout(500) // (the view is on its way)
    await shot(page, `plan-before-${name}`)
  }
  await messageBox(page).fill('Let customers keep a delivery address, but show me a plan first')
  await messageBox(page).press('Enter')
  const card = chat.locator('.cmd-approval').filter({ hasText: 'Approve this plan?' })
  await expect(card).toBeVisible({ timeout: 20_000 })
  await expect(lead).toContainText('Waits for your yes')
  await expect(canvas.locator('.plan-step-wait')).toHaveCount(6)
  await expect(step(1)).toContainText('For a Coder')
  await expect(step(5)).toContainText('For the Orchestrator, after 2, 3 and 4')
  await expect(canvas.locator('.step-agent, .react-flow__node-plan')).toHaveCount(0)
  // The card has them already: the chat shows them once.
  await expect(chat.locator('.step-list, .steps-line')).toHaveCount(0)
  await looks('once')
  // In the dark, and where a phone shows the Canvas in a tab of its own.
  const drawnIn = async (theme: string) => {
    await page.evaluate(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.reload()
    await expect(canvas.locator('.plan-step-wait')).toHaveCount(6)
  }
  await drawnIn('dark')
  await looks('once-koyu')
  await drawnIn('light')
  await page.setViewportSize({ width: 390, height: 900 })
  await expect(middleTabs(page).getByRole('tab', { name: 'Chat', exact: true })).toBeVisible()
  await middleTabs(page).getByRole('tab', { name: 'Canvas', exact: true }).click()
  await expect(canvas).toBeVisible()
  await looks('once-dar')
  await page.setViewportSize({ width: 1440, height: 900 })

  await card.getByRole('button', { name: /^Approve/ }).click()
  await expect(step(5)).toContainText('For the Orchestrator, after 2, 3 and 4', { timeout: 20_000 })
  await expect(lead).toContainText('6 steps, none started')
  await looks('sonra')
})

test('steps that wait for nothing between them stand side by side on a narrow canvas too', async ({ page }) => {
  test.setTimeout(110_000)
  letMapOn(0)
  await page.addInitScript(() => localStorage.setItem('koloni-theme', 'light'))
  const chat = page.getByRole('region', { name: 'Chat' })
  const canvas = page.locator('.canvas-flow')
  const steps = canvas.locator('.react-flow__node-step')
  const rows = () =>
    steps.evaluateAll(all => {
      const tops = all.map(one => new DOMMatrix(getComputedStyle(one).transform).f)
      return [...new Set(tops)].map(top => tops.filter(one => one === top).length)
    })
  /** On a canvas of about 430 px beside the chat, on a phone, and with all the room there is. */
  const stands = async (name: string, wanted: number[], work = false) => {
    for (const width of [1440, 913, 390]) {
      await page.setViewportSize({ width, height: 900 })
      if (width < 800) {
        await expect(middleTabs(page).getByRole('tab', { name: 'Chat', exact: true })).toBeVisible()
        await middleTabs(page).getByRole('tab', { name: 'Canvas', exact: true }).click()
      }
      await expect(canvas).toBeVisible()
      if (process.env.KOLONI_SHOTS) {
        await page.waitForTimeout(900) // (the view is on its way)
        await shot(page, `plan-side-${name}-${width}`)
      }
      await expect.poll(rows).toEqual(wanted)
      await expect.poll(() => tangles(page), { timeout: 10_000 }).toEqual([])
      if (work) await expect.poll(async () => (await canvas.locator('.plan-step-run').all()).length).toBe(3)
    }
    await page.setViewportSize({ width: 1440, height: 900 })
  }
  for (const count of [6, 3]) {
    await openFreshConversation(page, { root: mkdtempSync(path.join(os.tmpdir(), 'koloni-side-')) })
    await messageBox(page).fill(PAGES(count))
    await messageBox(page).press('Enter')
    await expect(steps).toHaveCount(count + 1, { timeout: 20_000 })
    await stands(`${count}`, count === 6 ? [3, 3, 1] : [3, 1])
  }
  await chat
    .locator('.cmd-approval')
    .filter({ hasText: 'Approve this plan?' })
    .getByRole('button', { name: /^Approve/ })
    .click()
  await expect(canvas.locator('.step-agent-run')).toHaveCount(3, { timeout: 20_000 })
  await stands('3-work', [3, 1], true)
  letMapOn(9)
})

test('a step from Chat opens beside the map or below it and leaves the draft in your hands', async ({ page }) => {
  test.setTimeout(150_000)
  letMapOn(0)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.setViewportSize({ width: 1920, height: 900 })
  await openFreshConversation(page, { root: mkdtempSync(path.join(os.tmpdir(), 'koloni-step-')) })
  const chat = page.getByRole('region', { name: 'Chat' })
  await messageBox(page).fill('Let customers keep a delivery address, but show me a plan first')
  await messageBox(page).press('Enter')
  await chat
    .locator('.cmd-approval')
    .filter({ hasText: 'Approve this plan?' })
    .getByRole('button', { name: /^Approve/ })
    .click({ timeout: 20_000 })
  // (The waiting plan's map has the same boxes: the work's.)
  await expect(page.locator('.react-flow__node-agent')).toContainText('6 steps, none started', { timeout: 20_000 })
  const box = page.locator('.plan-step').filter({ hasText: 'Tests for all of it' })
  await expect(box).toBeVisible({ timeout: 20_000 })
  await messageBox(page).fill('Keep this')
  await box.press('Enter')
  const panel = page.getByRole('complementary', { name: '5. Tests for all of it' })
  const position = () =>
    panel.evaluate(el => {
      const map = document.querySelector('.canvas-flow')!.getBoundingClientRect()
      const side = el.getBoundingClientRect()
      return side.left >= map.right ? 'right' : side.top >= map.bottom ? 'below' : 'over'
    })
  await expect.poll(position).toBe('right')
  await page.keyboard.press('Escape')
  await expect(box).toBeFocused()
  await page.setViewportSize({ width: 390, height: 900 })
  await middleTabs(page).getByRole('tab', { name: 'Chat', exact: true }).click()
  await chat.locator('.steps-line > button').click()
  await chat.getByRole('region', { name: 'Steps' }).getByRole('button', { name: 'Tests for all of it' }).click()
  await expect(panel).toBeVisible()
  await expect.poll(position).toBe('below')
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0)
  await panel.getByRole('button', { name: 'Leave it out' }).click()
  await expect(messageBox(page)).toBeFocused()
  await expect(messageBox(page)).toHaveValue('Keep this\n\nLeave step 5 out of the plan ("Tests for all of it"): ')
  letMapOn(6)
  await answerAsk(chat, 'Yes')
  await middleTabs(page).getByRole('tab', { name: 'Canvas', exact: true }).click()
  await expect(page.locator('.react-flow__node-agent')).toContainText('All 6 done', { timeout: 30_000 })
})
