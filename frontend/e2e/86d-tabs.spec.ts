// Slices 86d and 86e: the tabs over the canvas, one per project - opened by opening one of its chats, gone back to by
// their tab (its chat opened last), closed (no chat goes), brought back with "+", remembered across a reload, marked
// while one of its chats waits for you; a chat of one project stays in it as another is opened; a plain chat with no turn
// yet is given a folder; the last tab closed leaves the canvas alone; and a narrow window keeps to its width.
import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import {
  contrasts,
  e2eProject,
  LINK,
  OWN,
  openFreshConversation,
  rail,
  say,
  shot,
  answerAsk,
  projectPanel,
} from './helpers'
import { OUTSIDE_DIR } from './paths.mjs'

const tabs = (page: Page) => page.getByRole('tablist', { name: 'Open projects' })
const tab = (page: Page, name: string) => tabs(page).getByRole('tab', { name: new RegExp(`^${name}`) })
const title = (page: Page) => page.locator('.chat-name-title')

/** A chat, named, made as another window would (null: no folder): the page knows it once it reads the list again. */
async function namedChat(page: Page, name: string, projectId: string | null) {
  const made = await page.request.post('/api/conversations', { data: { project_id: projectId }, headers: OWN })
  expect(made.ok()).toBe(true)
  const id: string = (await made.json()).id
  expect((await page.request.patch(`/api/conversations/${id}`, { data: { title: name }, headers: OWN })).ok()).toBe(
    true,
  )
  return id
}

/** A folder of its own outside the project, made a project as "Open a folder…" makes it. */
async function folder(page: Page, name: string) {
  const at = path.join(OUTSIDE_DIR, name)
  mkdirSync(at, { recursive: true })
  const made = await page.request.post('/api/projects', { data: { root_path: at }, headers: OWN })
  expect(made.ok()).toBe(true)
  return (await made.json()).id as string
}

for (const theme of ['light', 'dark'] as const) {
  test(`a tab per project: gone back to by its tab, closed from its panel, brought back by "+", kept across a reload, marked while one of its chats waits (${theme})`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const [one, two] = [
      `flip the agents file, tab of slice 86d ${theme} ${Date.now()}`,
      `tabs two ${theme} ${Date.now()}`,
    ]
    await openFreshConversation(page)
    // (The first message names the chat; the scripted Lead asks before it changes .github/AGENTS.md: the chat waits for
    // you - 0.2.1's k-yol-kartsiz, a file tool waits on no card.)
    await page.getByLabel('Message', { exact: true }).fill(one)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(page.locator('[data-run="waiting_approval"]')).toBeVisible()
    await expect(tabs(page).getByRole('tab')).toHaveCount(1)
    await expect(tab(page, 'project')).toHaveAttribute('aria-selected', 'true')

    // A plain chat opened from the list, where its folder's group is closed: the "No folder" tab, the open one.
    const twoId = await namedChat(page, two, null)
    await rail(page, 'Chats').click()
    const list = page.locator('.conv-page')
    // (Chats lists the open project's chats: every folder's under All projects.)
    await list.getByLabel('Projects', { exact: true }).selectOption({ label: 'All projects' })
    // (The open chat waits for you: it stands above the groups.)
    const plain = list.getByRole('button', { name: 'No folder', exact: true })
    await expect(plain).toHaveAttribute('aria-expanded', 'false')
    await plain.click()
    await list.getByRole('button', { name: new RegExp(`^${two}`) }).click()
    await expect(tabs(page).getByRole('tab')).toHaveCount(2)
    await expect(tab(page, 'No folder')).toHaveAttribute('aria-selected', 'true')
    await expect(title(page)).toHaveText(two)
    // The project where a chat waits for you says so, though it is not the open one.
    await expect(tab(page, 'project')).toHaveAccessibleName('project, waits for you')
    await expect(tab(page, 'project')).toContainText('waits')
    const pieces = await page.locator('.open-chats').evaluate(contrasts)
    expect(pieces.length).toBeGreaterThan(0)
    expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `86e-tabs-${theme}`)

    // Its tab opens the chat opened last in that project.
    await tab(page, 'project').click()
    await expect(tab(page, 'project')).toHaveAttribute('aria-selected', 'true')
    await expect(title(page)).toHaveText(one)
    await tab(page, 'No folder').click()
    await expect(title(page)).toHaveText(two)

    // A reload keeps them.
    await page.reload()
    await expect(tabs(page).getByRole('tab')).toHaveCount(2)
    await expect(tab(page, 'project')).toBeVisible()
    await expect(tab(page, 'No folder')).toBeVisible()

    // Closed from its panel, never a chat with it: its neighbour is the open one.
    await (await projectPanel(page)).getByRole('button', { name: 'Close this tab' }).click()
    await expect(tabs(page).getByRole('tab')).toHaveCount(1)
    await expect(tab(page, 'project')).toHaveAttribute('aria-selected', 'true')
    await expect(tab(page, 'project')).toBeFocused()
    await expect(title(page)).toHaveText(one)
    expect((await page.request.get(`/api/conversations/${twoId}`)).ok()).toBe(true)

    // "+" brings it back, on its chat opened last; the project that is open is not offered.
    await page.getByRole('button', { name: 'Open another project' }).click()
    const offered = page.getByRole('dialog', { name: 'Open another project' })
    await expect(offered.getByRole('button', { name: /^project/ })).toHaveCount(0)
    await expect(offered.getByRole('button', { name: /^Choose a folder/ })).toBeVisible()
    expect((await offered.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `86e-tabs-add-${theme}`)
    await offered.getByRole('button', { name: /^Chat without a folder/ }).click()
    await expect(tab(page, 'No folder')).toHaveAttribute('aria-selected', 'true')
    await expect(title(page)).toHaveText(two)

    // (The file is not written: the answer was Leave it.)
    await tab(page, 'project').click()
    await answerAsk(page.getByRole('region', { name: 'Chat' }))
    await expect(page.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible()
  })
}

for (const [width, height] of [
  [1440, 900],
  [390, 844],
])
  test(`the last tab closed leaves the empty canvas with the ways back, kept across a reload; "+", Chats and Back open a chat again (${width} px)`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height })
    const id = await openFreshConversation(page)
    const name = `closed last ${width} ${Date.now()}`
    expect((await page.request.patch(`/api/conversations/${id}`, { data: { title: name }, headers: OWN })).ok()).toBe(
      true,
    )
    await expect(title(page)).toHaveText(name)
    const chat = page.getByRole('region', { name: 'Chat' })
    const none = page.getByText('Open a project, or go back to a chat.')
    const add = page.getByRole('button', { name: 'Open a project' }).first()
    const nothingOpen = async () => {
      await expect(none).toBeVisible()
      await expect(page.getByRole('tab')).toHaveCount(0)
      await expect(chat).toHaveCount(0)
      await expect(page.locator('.canvas-row')).toHaveCount(0)
      await expect(add).toBeVisible()
    }

    await (await projectPanel(page)).getByRole('button', { name: 'Close this tab' }).click()
    await nothingOpen()
    await expect(add).toBeFocused()
    expect((await page.request.get(`/api/conversations/${id}`)).ok()).toBe(true)
    // The canvas has the whole width, its line stands in the middle of it, and the page is no wider than the window.
    const [canvas, line] = [(await page.locator('.canvas').boundingBox())!, (await none.boundingBox())!]
    expect(canvas.x + canvas.width).toBe(width)
    expect(Math.abs(line.x + line.width / 2 - (canvas.x + canvas.width / 2))).toBeLessThan(2)
    expect(line.x).toBeGreaterThan(canvas.x)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    expect((await none.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await shot(page, `86d-nothing-open-${width}`)

    // A reload opens none, and neither does a page opened anew.
    await page.reload()
    await nothingOpen()
    await page.goto('about:blank')
    await page.goto(LINK)
    await nothingOpen()

    // The project by its button, which opens what "+" does: its chat opened last. (Delete closes the last tab too.)
    await none.getByRole('button', { name: 'Open a project' }).click()
    const offered = page.getByRole('dialog', { name: 'Open a project' })
    await shot(page, `86d-nothing-open-add-${width}`)
    await offered.getByRole('button', { name: /^project/ }).click()
    await expect(title(page)).toHaveText(name)
    await expect(chat).toBeVisible()
    await tab(page, 'project').press('Delete')
    await nothingOpen()
    // The browser's Back, and a chat of the list.
    await page.goBack()
    await expect(title(page)).toHaveText(name)
    await tab(page, 'project').press('Delete')
    await none.getByRole('button', { name: 'Chats' }).click()
    await page
      .locator('.conv-page')
      .getByRole('button', { name: new RegExp(`^${name}`) })
      .click()
    await expect(title(page)).toHaveText(name)
    await expect(none).toHaveCount(0)
  })

test('another project opened by "+" gets its own tab and a new chat, the first chat left in its own; a plain chat with no turn yet is given a folder, its tab with it', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  const name = `other86e-${Date.now()}`
  const other = await folder(page, name)
  const oldId = await openFreshConversation(page)
  const box = page.getByLabel('Message', { exact: true })
  await say(page, 'what can you do here, 86a', 'I can read the files here.')
  await expect(tabs(page).getByRole('tab')).toHaveCount(1)
  await box.fill('half a thought')

  await page.getByRole('button', { name: 'Open another project' }).click()
  await page
    .getByRole('dialog', { name: 'Open another project' })
    .getByRole('button', { name: new RegExp(`^${name}`) })
    .click()
  await expect(tab(page, name)).toHaveAttribute('aria-selected', 'true')
  await expect(tabs(page).getByRole('tab')).toHaveCount(2)
  await expect(title(page)).toHaveText('New conversation')
  expect((await (await page.request.get(`/api/conversations/${oldId}`)).json()).conversation.project_id).toBe(
    await e2eProject(page),
  )
  const listed: { id: string; project_id: string | null }[] = await (
    await page.request.get('/api/conversations')
  ).json()
  expect(listed.filter(c => c.project_id === other)).toHaveLength(1)
  // The first chat's tab still opens it, with what was half written there.
  await expect(box).toHaveValue('')
  await tab(page, 'project').click()
  await expect(title(page)).toHaveText('what can you do here, 86a')
  await expect(box).toHaveValue('half a thought')
  await box.fill('')

  // A plain chat, with no turn yet, given a folder from its tab: it moves, and its tab with it.
  await page.getByRole('button', { name: 'Open another project' }).click()
  await page.getByRole('button', { name: /^Chat without a folder/ }).click()
  await expect(tab(page, 'No folder')).toHaveAttribute('aria-selected', 'true')
  await (await projectPanel(page)).getByRole('button', { name: 'New chat' }).click()
  await expect(title(page)).toHaveText('New conversation')
  await (await projectPanel(page)).getByRole('button', { name: new RegExp(`^${name}`) }).click()
  await expect(tab(page, name)).toHaveAttribute('aria-selected', 'true')
  await expect(tabs(page).getByRole('tab')).toHaveCount(3)
})

for (const theme of ['light', 'dark'] as const)
  test(`at 700 px the tabs keep to the window: names cut short, the rest in "+N", the top bar over them (${theme})`, async ({
    page,
  }) => {
    await page.setViewportSize({ width: 700, height: 800 })
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const stamp = Date.now()
    const ids: string[] = []
    for (let n = 1; n <= 6; n++) {
      const id = await folder(page, `narrow ${n} ${theme} ${stamp} with a name far too long for its tab`)
      await namedChat(page, `in narrow ${n}`, id)
      ids.push(id)
    }
    // Remembered from before: six tabs (the newest chat's, which KOLONİ opens on, among them).
    await page.addInitScript(remembered => localStorage.setItem('koloni-open-chats', JSON.stringify(remembered)), ids)
    await page.goto(LINK)
    await page.getByLabel('Message', { exact: true }).waitFor()
    await expect(tabs(page).getByRole('tab').first()).toBeVisible()
    const more = page.getByRole('button', { name: /^\d+ more open projects?(, \d+ waiting)?$/ })
    await expect(more).toBeVisible()
    expect(await tabs(page).getByRole('tab').count()).toBeLessThan(6)

    const row = page.locator('.open-chats')
    expect(await row.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    const add = page.getByRole('button', { name: 'Open another project' })
    const [bar, strip] = [(await page.locator('.topbar').boundingBox())!, (await row.boundingBox())!]
    for (const each of [bar, strip, (await more.boundingBox())!, (await add.boundingBox())!])
      expect(each.x + each.width).toBeLessThanOrEqual(700)
    // (the row under the bar, not over it)
    expect(bar.y + bar.height).toBeLessThanOrEqual(strip.y + 1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(700)
    // a name too long for its tab is cut short
    expect(
      await page
        .locator('.open-chat-title')
        .first()
        .evaluate(el => el.scrollWidth > el.clientWidth),
    ).toBe(true)
    await shot(page, `86e-tabs-700-${theme}`)

    // One from the list opens, and has a tab in the row.
    await more.click()
    const list = page.getByRole('dialog', { name: 'More open projects' })
    for (const each of [row, list])
      expect((await each.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    // (a line each, not a tab's width tall)
    expect((await list.getByRole('button').first().boundingBox())!.height).toBeLessThan(40)
    await shot(page, `86e-tabs-700-more-${theme}`)
    const listed = list.getByRole('button').first()
    const name = (await listed.getAttribute('aria-label'))!.split(',')[0]
    await listed.click()
    await expect(tab(page, name)).toHaveAttribute('aria-selected', 'true')
  })

test('K67: a chat chosen is written to at once: while it loads the message box is its own, and nothing goes to the chat before', async ({
  page,
}) => {
  const before = await openFreshConversation(page)
  const chosen = await namedChat(page, `slow to open ${Date.now()}`, null)
  await page.reload()
  const box = page.getByLabel('Message', { exact: true })
  await box.fill('for the chat before')
  let letGo = () => {}
  const held = new Promise<void>(resolve => (letGo = resolve))
  await page.route(`**/api/conversations/${chosen}?turns=*`, async route => {
    await held
    await route.continue()
  })
  await rail(page, 'Chats').click()
  const list = page.locator('.conv-page')
  await list.getByLabel('Projects', { exact: true }).selectOption({ label: 'All projects' })
  const row = list.getByRole('button', { name: /^slow to open/ })
  if (!(await row.isVisible())) await list.getByRole('button', { name: 'No folder', exact: true }).click()
  await row.click()
  await expect(page.getByText('Opening the chat…')).toBeVisible()
  await expect(box).toHaveValue('')
  await box.fill('for the chosen one')
  await box.press('Enter')
  await shot(page, '86d-opening')
  await expect(box).toHaveValue('for the chosen one')
  letGo()
  await expect(title(page)).toHaveText(/^slow to open/)
  await expect(page.getByText('Opening the chat…')).toHaveCount(0)
  await expect(box).toHaveValue('for the chosen one')
  await box.press('Enter')
  const said = async (id: string) =>
    ((await (await page.request.get(`/api/conversations/${id}`)).json()).messages as { content: string }[]).map(
      one => one.content,
    )
  await expect.poll(() => said(chosen)).toContain('for the chosen one')
  expect(await said(before)).toEqual([])
})
