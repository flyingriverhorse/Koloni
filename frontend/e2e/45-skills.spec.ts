import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { contrasts, openFreshConversation, rail } from './helpers'
import { SKILL_DIR } from './paths.mjs'

/** A skill's folder of the user's, made afresh. */
function skillFolder(name: string, files: Record<string, string>) {
  const folder = path.join(SKILL_DIR, name)
  rmSync(folder, { recursive: true, force: true })
  for (const [rel, content] of Object.entries(files)) {
    mkdirSync(path.dirname(path.join(folder, rel)), { recursive: true })
    writeFileSync(path.join(folder, rel), content)
  }
  return folder
}

test('a skill added on the Tools page is open to every agent, its jar says who read it, and the Lead adds another', async ({
  page,
}) => {
  const tidy = skillFolder('tidy', {
    'SKILL.md':
      '---\nname: tidy\ndescription: Keep changes small.\nallowed-tools: Read, Grep\n---\nWrite the least code that works.\n',
    'scripts/check.py': "print('ok')\n",
    LICENSE: 'MIT License\n\nCopyright (c) someone\n',
    '.env': 'TOKEN=abc\n',
  })
  skillFolder('plain', { 'SKILL.md': '---\nname: plain\ndescription: Say it plainly.\n---\nShort words.\n' })
  await openFreshConversation(page)

  await rail(page, 'Tools').click()
  await page.getByRole('tab', { name: /^Skills/ }).click()
  const skills = page.getByRole('tabpanel', { name: /^Skills/ })
  await expect(skills).toBeVisible()
  await page.getByRole('button', { name: 'Add your own' }).click()
  await page.getByRole('menuitem', { name: /^A skill/ }).click()
  // The folder is read, and its licence and scripts are shown before it is kept.
  await skills.getByLabel('Skill folder').fill(tidy)
  await skills.getByRole('button', { name: 'Read the folder' }).click()
  await expect(skills.getByText('MIT License').first()).toBeVisible()
  await expect(skills.getByText('Its scripts:').first()).toContainText('scripts/check.py')
  // slice 92: what it declares it may use is said, and that KOLONİ gives it none of that
  await expect(skills.getByText(/^It declares allowed-tools:/)).toContainText(
    'Read, Grep. KOLONİ gives a skill none of them',
  )
  await expect(skills.getByLabel('Run the scripts of tidy without asking')).toBeChecked()
  // what is not copied is said, and each script can be read before the yes
  await expect(skills.getByText('Not copied:')).toContainText('.env')
  await skills.getByText('Show scripts/check.py').click()
  await expect(skills.getByText("print('ok')")).toBeVisible()
  await skills.getByRole('button', { name: 'Add skill' }).click()
  // Kept: its jar, open, read by no one yet; its SKILL.md beside its files - the .env was not copied.
  const jar = skills.getByRole('button', { name: /^Tidy/ })
  await expect(jar).toHaveAttribute('aria-expanded', 'true')
  await expect(jar).toContainText('Not read lately')
  const panel = skills.getByRole('region', { name: 'Keep changes small.' })
  await panel.getByRole('button', { name: 'Read it' }).click()
  await expect(panel.getByText(/Write the least code that works\./)).toBeVisible()
  await expect(panel.getByText('LICENSE, SKILL.md, scripts/check.py')).toBeVisible()

  // Nobody is asked who should have it; the panel says what it asks for.
  await expect(panel.getByText('read files', { exact: true })).toBeVisible()
  await expect(panel.getByRole('button', { name: /Coder/ })).toHaveCount(0)
  expect((await skills.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])

  // The Lead adds one: no card (0.2.1's k-ag-kartsiz) - it goes to Full auto's judge (switched off as the e2e app
  // starts: it is added, and its row says so).
  await rail(page, 'Canvas').click()
  const chat = page.getByRole('region', { name: 'Chat' })
  await page.getByLabel('Message', { exact: true }).fill('add the plain skill')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The skill is added.')).toBeVisible()
  await expect(chat.getByText('Add this skill?')).toHaveCount(0)

  // The Lead reads the first one, given to nobody: a bee on its jar, and the panel says so.
  await page.getByLabel('Message', { exact: true }).fill('read the tidy skill')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The skill is read.')).toBeVisible()
  await rail(page, 'Tools').click()
  await page.getByRole('tab', { name: /^Skills/ }).click()
  await expect(skills.getByRole('button', { name: /^Plain/ })).toContainText('Not read lately')
  await expect(jar).toContainText('Orchestrator')
  await jar.click()
  await expect(panel.getByText(/Read in 1 job in the last 30 days: Orchestrator 1\./)).toBeVisible()
  // Turned off, it is empty and no agent sees it.
  await panel.getByRole('button', { name: 'Turn off' }).click()
  await expect(jar).toContainText('Turned off')
  await expect(panel.getByText('It is turned off: no agent sees it.')).toBeVisible()
})
