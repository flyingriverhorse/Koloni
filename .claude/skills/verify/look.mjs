// node look.mjs <address> <picture.png> [width] ["<chat title>"]: a picture of a page, and its errors.
import { createRequire } from 'node:module'

const { chromium } = createRequire(new URL('../../../frontend/', import.meta.url))('@playwright/test')
const [address, picture, width = '1280', chat] = process.argv.slice(2)
if (!picture) {
  console.error('node look.mjs <address> <picture.png> [width] ["<chat title>"]')
  process.exit(2)
}
const browser = await chromium.launch()
try {
  const page = await browser.newPage({ viewport: { width: Number(width), height: 900 } })
  page.on('pageerror', (error) => console.log('page error:', error.message))
  page.on('console', (line) => line.type() === 'error' && console.log('console error:', line.text()))
  await page.goto(address)
  if (chat) {
    await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: /^Chats/ }).click()
    await page.locator('select').filter({ hasText: 'All projects' }).first().selectOption({ label: 'All projects' })
    await page.getByPlaceholder(/search/i).first().fill(chat)
    await page.locator('.conv-row, .chat-cell').getByText(chat).first().click()
    await page.getByText('Opening the chat').first().waitFor({ state: 'hidden' })
  }
  await page.waitForTimeout(2000) // (the page keeps a stream open: it is never idle)
  await page.screenshot({ path: picture })
  const wide = await page.evaluate(() => document.documentElement.scrollWidth)
  console.log(`${picture}: ${width} px wide${wide > Number(width) ? `, but its content is ${wide}` : ''}`)
} finally {
  await browser.close()
}
