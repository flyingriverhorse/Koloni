import { appendFileSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { openFreshConversation, OWN, say } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const FOLDER = path.join(PROJECT_DIR, 'chart-log')
test.afterEach(() => rmSync(FOLDER, { recursive: true, force: true }))

test('a chart draws its file as it grows: not there yet, a gap, a line half written', async ({ page }) => {
  await page.setViewportSize({ width: 1500, height: 900 })
  const id = await openFreshConversation(page)
  await say(page, 'hello', 'Hello! Ask me to read or change a file.')
  const chart = { file: 'chart-log/loss.csv', as: 'line', x: 'round', y: ['train', 'held out'], title: 'Loss by round' }
  const put = await page.request.patch(`/api/conversations/${id}/canvas`, {
    headers: OWN,
    data: { put: [{ id: 'loss', chart }] },
  })
  expect(put.ok(), await put.text()).toBe(true)
  await page.getByRole('button', { name: 'Drawings' }).click()
  const box = page.locator('.drawn-chart')
  await expect(box).toContainText('Not there yet')
  await expect(box).toContainText('From chart-log/loss.csv: train, held out by round')

  // No model is asked from here on: the file alone changes.
  mkdirSync(FOLDER, { recursive: true })
  const file = path.join(FOLDER, 'loss.csv')
  writeFileSync(file, 'round,train,held out\n1,0.9,0.95\n2,0.7,\n3,0.5,0.6\n')
  const rows = box.getByRole('slider', { name: 'The rows of Loss by round' })
  await expect(rows).toHaveAttribute('aria-valuetext', 'round 3: train 0.5, held out 0.6')
  await expect(box).toContainText('Last read')
  // The gap: two lone points and no line over the number that is not there.
  await expect(box.locator('.chart-2 circle:not(.chart-spot)')).toHaveCount(2)
  await expect(box.locator('.chart-plot .chart-2 path')).toHaveAttribute('d', '')

  appendFileSync(file, '4,0.4,0.5\n5,0.')
  await expect(rows).toHaveAttribute('aria-valuetext', 'round 4: train 0.4, held out 0.5')
  appendFileSync(file, '31,0.45\n')
  await expect(rows).toHaveAttribute('aria-valuetext', 'round 5: train 0.31, held out 0.45')

  // Read with the pointer, and with the keys, which leave the chart where it stands.
  const stood = await box.boundingBox()
  await rows.locator('svg').hover({ position: { x: 60, y: 60 } })
  await expect(box.locator('.chart-key')).toContainText('round 1')
  expect(await box.boundingBox()).toEqual(stood)
  await page.mouse.move(5, 5)
  await rows.focus()
  await rows.press('ArrowLeft')
  await expect(box.locator('.chart-key')).toContainText('round 4')
  expect(await box.boundingBox()).toEqual(stood)

  // A larger box gives the plot more room, and no larger letters or lines; a smaller one takes it back.
  const svg = rows.locator('svg')
  const drawn = () =>
    svg.evaluate((el: SVGSVGElement) => {
      const room = el.parentElement!
      const zoom = room.getBoundingClientRect().width / room.offsetWidth
      return {
        grown: Number((el.getScreenCTM()!.a / zoom).toFixed(1)),
        wide: room.offsetWidth,
        high: room.offsetHeight,
      }
    })
  expect(await drawn()).toEqual({ grown: 1, wide: 292, high: 160 })
  for (const [size, wide, high] of [
    [[1000, 420], 970, 250],
    [[330, 900], 300, 700],
    [[330, 300], 300, 160],
  ] as const) {
    await page.request.patch(`/api/conversations/${id}/canvas`, {
      headers: OWN,
      data: { put: [{ id: 'loss', chart, size }] },
    })
    await expect.poll(drawn).toMatchObject({ grown: 1, wide })
    const now = (await drawn()).high
    if (high === 160) expect(now).toBe(160)
    else expect(now).toBeGreaterThan(high)
  }
})
