import { readFileSync } from 'node:fs'
import { expect, test } from './fixtures'
import { editRole, openFreshConversation, rail, shot } from './helpers'
import { FAKE_MCP, MCP_PLAN, MCP_RECORD, PROJECT_DIR, PYTHON } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

/** What the stand-in server wrote down: each time it started, and each call it got. */
const recorded = () =>
  readFileSync(MCP_RECORD, 'utf8')
    .split('\n')
    .filter(Boolean)
    .map(
      line => JSON.parse(line) as { event: string; cwd?: string; files?: string[]; name?: string; arguments?: unknown },
    )

test('an MCP server is added on the Tools page, read, given to the Lead, and a call of its tool is asked about', async ({
  page,
}) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  // The user adds a program that speaks MCP: its command a line an argument, its plan in a variable.
  await rail(page, 'Tools').click()
  // The Servers tab's one line; that a server runs with your rights, and the rest, are behind its ⓘ.
  const servers = page.getByRole('tabpanel', { name: /^Servers/ })
  const about = servers.locator('.tools-lead').getByRole('button', { name: 'About this' })
  await expect(
    servers.getByText('“Runs without asking” is your word: KOLONİ cannot check that a tool only reads.'),
  ).toBeHidden()
  await about.click()
  await expect(
    servers.getByText('“Runs without asking” is your word: KOLONİ cannot check that a tool only reads.'),
  ).toBeVisible()
  await expect(servers.locator('.tools-lead')).toContainText('A server runs with your rights on this machine.')
  await expect(servers.locator('.tools-lead')).toContainText(
    'It is started in an empty folder of KOLONİ’s own, never in a project or a working copy',
  )
  await page.keyboard.press('Escape')
  // With no server the meadow is empty and the page offers the ready ones; your own is added by hand, from the menu.
  await expect(page.getByText('Nothing planted yet')).toBeVisible()
  await expect(servers.getByRole('button', { name: /^Add / })).toHaveCount(8)
  await page.getByRole('button', { name: 'Add your own' }).click()
  await page.getByRole('menuitem', { name: /^A server, by hand/ }).click()
  const form = page.locator('form.tools-editor')
  await form.getByLabel('Name', { exact: true }).fill('fake')
  await form.getByLabel('Command', { exact: true }).fill(`${PYTHON}\n${FAKE_MCP}`)
  await page.getByRole('button', { name: 'Add a variable' }).click()
  await form.getByLabel('Variable 1', { exact: true }).fill('FAKE_MCP_PLAN')
  await form.getByLabel('Value 1', { exact: true }).fill(MCP_PLAN)
  await page.getByRole('button', { name: 'Add server' }).click()
  // Saved: its flower is a bud, its panel open; the variable is there by its name (in its setup), its value not shown back.
  const flower = page.getByRole('button', { name: /^fake / })
  await expect(flower).toContainText('Not started yet')
  await expect(flower).toHaveAttribute('aria-expanded', 'true')
  await form.getByRole('button', { name: 'Its setup' }).click()
  await expect(page.getByLabel('New value of FAKE_MCP_PLAN')).toHaveValue('')
  await expect(page.getByText(/Its tools have not been read yet: no agent is offered any\./)).toBeVisible()

  // Its tools are read once - the server is started for that, and ended - and are listed as the server describes them.
  await page.getByRole('button', { name: 'Read its tools' }).click()
  await expect(form.getByRole('status')).toContainText(
    '8 tools read. New: echo, where, boom, picture, big, hang, die, sample.',
  )
  // nobody has it yet: who may use it is opened next to be ticked
  await expect(page.getByRole('group', { name: 'Who may use it' })).toBeVisible()
  await shot(page, '28b-tools-form')
  await form.getByRole('button', { name: 'Choose which tools' }).click()
  const echo = page.getByRole('row', { name: /^echo/ })
  await expect(echo).toContainText('“Says back what it is given.”')
  await expect(echo).toContainText(/about [\d,]+ characters/)
  await expect(echo.getByRole('button', { name: 'Ask', exact: true })).toHaveAttribute('aria-pressed', 'true')
  // its inputs are the server's words too, and can be read before a mark is given
  await echo.getByText('Its inputs, as an agent is given them').click()
  await expect(echo.locator('pre')).toContainText('"required"')
  await expect(page.getByText(/8 tools on: about [\d,]+ characters added to every model step/)).toBeVisible()
  // Slice 92: a server added is watched - a second model looks at every call (0.2.1's k-ag-kartsiz: no card) - until
  // it is trusted.
  const panel = page.locator('#tools-panel-servers .open-panel')
  await expect(panel).toContainText('You have not trusted it yet: a second model looks at each use first')
  await expect(flower).toContainText('No agent has it yet, watched')
  await expect(page.getByRole('tab', { name: 'Servers 1 watching' })).toBeVisible()
  // Turned off it is given to no agent, and says so; on again, as it was.
  await panel.getByRole('button', { name: 'Turn off' }).click()
  await expect(flower).toContainText('Turned off')
  await panel.getByRole('button', { name: 'Turn on' }).click()
  await expect(flower).toContainText('No agent has it yet, watched')
  // One the user does not want offered is switched off, and the sum counts one fewer.
  const hang = page.getByRole('group', { name: 'When an agent calls hang' })
  await hang.getByRole('button', { name: 'Off', exact: true }).click()
  await expect(hang.getByRole('button', { name: 'Off', exact: true })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByText(/7 tools on: /)).toBeVisible()

  // The Lead may use it - its box says Orchestrator, as everywhere; the role's own page names it. (The box is ticked
  // once the role is saved.)
  await form.getByRole('button', { name: 'Choose which agents' }).click()
  await page.getByLabel('Orchestrator', { exact: true }).click()
  await expect(page.getByLabel('Orchestrator', { exact: true })).toBeChecked()
  await expect(flower).toContainText('7 tools, watched')
  await shot(page, '28b-tools-page')
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await editRole(page, 'Lead', 'Tools')
  await expect(page.getByRole('button', { name: 'fake, on the Tools page' })).toBeVisible()
  await expect(page.getByText(/^May use/)).toContainText('· 1 MCP server ·')

  // The Lead calls the tool: no card (0.2.1's k-ag-kartsiz) - it goes to Full auto's judge, told the server is not
  // trusted yet (switched off as the e2e app starts: it runs, said so); its row says what KOLONİ saw.
  await rail(page, 'Canvas').click()
  await page.getByLabel('Message', { exact: true }).fill('echo through the server')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The server echoed it.')).toBeVisible()
  await expect(chat.getByText('Allow this?', { exact: true })).toHaveCount(0)
  await expect(
    chat.getByText(
      /^KOLONİ saw: it calls "echo" of the user's MCP server "fake"; the user has not trusted this server/,
    ),
  ).toBeVisible()
  await shot(page, '28b-judged')
  await expect(page.getByText('DONE', { exact: true })).toBeVisible()
  await expect(chat.getByRole('button', { name: /^fake · echo\s*done$/ })).toBeVisible()
  // it ran in an empty folder of KOLONİ's own - not in the project - and got what the user was shown
  const [, started, called] = recorded()
  expect(started.event).toBe('start')
  expect(started.files).toEqual([])
  expect(started.cwd?.toLowerCase().startsWith(PROJECT_DIR.toLowerCase())).toBe(false)
  expect(called).toMatchObject({ event: 'call', name: 'echo', arguments: { text: 'hi from the page' } })

  // Put back, so that later runs start without it: deleting the server takes it from the Lead too.
  await rail(page, 'Tools').click()
  await flower.click()
  // its last call is on record, with who made it
  await expect(panel).toContainText(/Last called by Orchestrator, .* ago\./)
  // trusted, it is watched no more (its calls go back to the marks and the level)
  await page.getByRole('button', { name: 'Trust this server' }).click()
  await expect(page.getByRole('button', { name: 'Trust this server' })).toHaveCount(0)
  await expect(flower).toContainText(/7 tools$/)
  await expect(page.getByRole('tab', { name: 'Servers', exact: true })).toBeVisible()
  await panel.getByRole('button', { name: 'Remove', exact: true }).click()
  await expect(panel).toContainText('What was typed for FAKE_MCP_PLAN is deleted.')
  await panel.getByRole('button', { name: 'Remove it' }).click()
  await expect(page.getByText('Nothing planted yet')).toBeVisible()
  await page.getByRole('button', { name: 'Agents', exact: true }).click()
  await editRole(page, 'Lead', 'Tools')
  await expect(page.getByText(/^May use/)).toContainText('· 0 MCP servers ·')
})
