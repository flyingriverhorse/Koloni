// Voice in the browser (slice 32a; since 0.2.2 with the speech models on this computer): Talk, dictation into the
// message box, the Lead's answer read aloud, the models' window and Settings › Voice. The models are not here: what
// they would answer (/api/voice/*) the test answers itself. The microphone is Chromium's own stand-in, which beeps:
// its sound goes through the page's real path. Nothing is recorded.
import { expect, test, type Page } from './fixtures'
import { contrasts, openFreshConversation, settled, shot, voiceSettings } from './helpers'

test.use({
  permissions: ['microphone'],
  launchOptions: {
    args: ['--disable-audio-output', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
  },
})

/** A real WAV of silence, `ms` long (16 kHz, one channel, 16 bit). */
function silence(ms: number) {
  const data = 32 * ms
  const wav = Buffer.alloc(44 + data)
  wav.write('RIFF', 0)
  wav.writeUInt32LE(36 + data, 4)
  wav.write('WAVEfmt ', 8)
  wav.writeUInt32LE(16, 16)
  wav.writeUInt16LE(1, 20) // PCM
  wav.writeUInt16LE(1, 22) // one channel
  wav.writeUInt32LE(16000, 24)
  wav.writeUInt32LE(32000, 28)
  wav.writeUInt16LE(2, 32)
  wav.writeUInt16LE(16, 34)
  wav.write('data', 36)
  wav.writeUInt32LE(data, 40)
  return wav
}

type Heard = {
  state?: string
  partial?: string
  said?: { text: string; over: boolean; order: string; unsure: boolean }[]
  cut?: boolean
}

/** The speech models as the page sees them: here or not, what they hear next, what they were given to read. */
async function standIns(page: Page, { here = true, sound = 100 } = {}) {
  const voice = { said: [] as string[], hears: [] as Heard[], bytes: 0, reading: false, asked: [] as string[] }
  const part = (name: string, size: number, disk: number) => ({
    name,
    state: here ? 'here' : 'none',
    got: 0,
    size,
    disk,
    error: null,
  })
  const models = {
    package: true,
    parts: [
      part('reading', 128_774_318, 145_295_768),
      part('listening', 564_434_061, 1_037_257_645),
      part('card', 618_000_000, 618_000_000),
    ],
    writer: { choice: 'auto', by: 'processor', card: '', why: '', failed: false },
  }
  const writes = (choice: string) => {
    const card = here && choice !== 'processor'
    const why = here || choice === 'processor' ? '' : 'what the graphics card needs is not downloaded'
    models.writer = { choice, by: card ? 'card' : 'processor', card: card ? 'A card' : '', why, failed: false }
  }
  writes('auto')
  await page.route('**/api/voice/**', async route => {
    const url = new URL(route.request().url())
    const what = url.pathname.replace('/api/voice/', '')
    if (what === 'say') {
      voice.said.push(route.request().postDataJSON().text)
      return route.fulfill({ status: 200, contentType: 'audio/wav', body: silence(sound) })
    }
    if (what === 'listen') return route.fulfill({ json: { listener: 'l1' } })
    if (what === 'hear') {
      voice.bytes += route.request().postDataBuffer()?.length ?? 0
      voice.reading = url.searchParams.get('reading') === 'true'
      const quiet = { state: 'quiet', open: true, partial: '', said: [], cut: false, holds: false, note: null }
      return route.fulfill({ json: { ...quiet, ...voice.hears.shift() } })
    }
    voice.asked.push(`${route.request().method()} ${what}`)
    if (what === 'writer') writes(route.request().postDataJSON().choice)
    return route.fulfill({ json: models })
  })
  return voice
}

const chatOf = (page: Page) => page.getByRole('region', { name: 'Chat' })
const box = (page: Page) => page.getByLabel('Message', { exact: true })

test('Talk: what is said is sent, marked as spoken, and its short line is read; the draft stays; cutting in stops the reading; “Sesi kapat” ends it', async ({
  page,
}) => {
  const voice = await standIns(page, { sound: 60_000 })
  await openFreshConversation(page)
  const chat = chatOf(page)
  await box(page).fill('half a thought')
  await chat.getByRole('button', { name: 'Talk', exact: true }).click()
  const line = chat.getByRole('group', { name: 'Talk' })
  await expect(line.getByRole('status')).toHaveText('Listening')
  // The microphone's sound came through the page as 16-bit pieces.
  expect(voice.bytes).toBeGreaterThan(0)
  expect(voice.bytes % 2).toBe(0)

  const sent = page.waitForRequest(request => request.method() === 'POST' && request.url().endsWith('/messages'))
  voice.hears.push({ said: [{ text: 'How is the total worked out?', over: false, order: '', unsure: false }] })
  expect((await sent).postDataJSON()).toMatchObject({
    content: 'How is the total worked out?',
    by_voice: true,
    pasted: [],
    spoken: { style: '' },
  })
  await expect(chat.locator('.msg-user').getByText('Spoken', { exact: true })).toBeVisible()
  await expect.poll(() => voice.said, { timeout: 20_000 }).toEqual(['It adds the tax once, twenty percent.'])
  await expect(line.getByRole('status')).toContainText('Reading the answer')
  await expect.poll(() => voice.reading).toBe(true)
  await expect(box(page)).toHaveValue('half a thought')

  voice.hears.push({ state: 'hearing', cut: true })
  await expect(chat.getByRole('button', { name: 'Stop reading' })).toHaveCount(0)
  voice.hears.push({ said: [{ text: 'Sesi kapat.', over: false, order: 'end', unsure: false }] })
  await expect(line).toHaveCount(0)
  await expect(chat.getByRole('button', { name: 'Talk', exact: true })).toHaveAttribute('aria-pressed', 'false')
})

test('without the models Talk opens the window that downloads them, with what they weigh and where they come from', async ({
  page,
}) => {
  const voice = await standIns(page, { here: false })
  await openFreshConversation(page)
  await chatOf(page).getByRole('button', { name: 'Talk', exact: true }).click()
  const window = page.getByRole('dialog', { name: 'Talk with KOLONİ' })
  await expect(window).toContainText('They come from GitHub (k2-fsa/sherpa-onnx)')
  await window.getByRole('button', { name: /^Download both/ }).click()
  await expect.poll(() => voice.asked).toEqual(expect.arrayContaining(['POST models/reading', 'POST models/listening']))
  await page.keyboard.press('Escape')
  await expect(window).toHaveCount(0)
})

test('what is said is written into the message box and not sent; Auto-read reads the whole answer as it comes, its code as a code block', async ({
  page,
}) => {
  const voice = await standIns(page)
  await openFreshConversation(page)
  const chat = chatOf(page)
  await (await voiceSettings(page)).getByLabel(/^Whole answer/).check()
  await page.getByRole('button', { name: 'Close settings' }).click()
  const posted: string[] = []
  page.on('request', request => {
    if (request.method() === 'POST' && request.url().endsWith('/messages')) posted.push(request.postData() ?? '')
  })
  await chat.getByRole('button', { name: 'Dictate' }).click()
  voice.hears.push({ said: [{ text: 'how is the total worked out?', over: false, order: '', unsure: false }] })
  await expect(box(page)).toHaveValue('how is the total worked out?')
  await chat.getByRole('button', { name: 'Dictate' }).click()
  await expect(chat.getByRole('button', { name: 'Dictate' })).toHaveAttribute('aria-pressed', 'false')
  expect(posted).toEqual([])

  await chat.getByRole('button', { name: 'Auto-read' }).click()
  await expect(chat.getByRole('button', { name: 'Auto-read' })).toHaveAttribute('aria-pressed', 'true')
  await chat.getByRole('button', { name: 'Send', exact: true }).click()
  await expect
    .poll(() => voice.said, { timeout: 20_000 })
    .toEqual(['The total adds the tax once.', 'It is twenty percent.', 'Code block, 1 line.'])
  // Not asked for a line to say, the Lead wrote none, and none is taken off.
  expect(JSON.parse(posted[0])).not.toHaveProperty('spoken')
  await expect(chat.getByText(/^Said aloud/)).toHaveCount(0)
  // Remembered in this browser.
  await page.reload()
  await expect(chatOf(page).getByRole('button', { name: 'Auto-read' })).toHaveAttribute('aria-pressed', 'true')
})

test('Auto-read of a short summary: the message asks for a line to say, it is kept off the written answer, read at the end of the turn and shown under it', async ({
  page,
}) => {
  const voice = await standIns(page, { sound: 60_000 })
  await openFreshConversation(page)
  const chat = chatOf(page)
  // (Voice is a section of Settings: this browser's.)
  const panel = await voiceSettings(page)
  await expect(panel).toContainText('KOLONİ keeps no sound.')
  await expect(panel.getByLabel(/^Summary/)).toBeChecked()
  await panel.getByLabel('How the Orchestrator speaks').fill('short and friendly')
  await page.getByRole('button', { name: 'Close settings' }).click()
  await chat.getByRole('button', { name: 'Auto-read' }).click()
  await page.getByLabel('Message', { exact: true }).fill('how is the total worked out?')
  const sent = page.waitForRequest(request => request.method() === 'POST' && request.url().endsWith('/messages'))
  await chat.getByRole('button', { name: 'Send', exact: true }).click()
  expect((await sent).postDataJSON().spoken).toEqual({ style: 'short and friendly' })
  await expect(chat.getByText('It adds the tax once, twenty percent.')).toBeVisible({ timeout: 20_000 })
  await expect(chat.locator('.msg-said')).toHaveText('Said aloud: It adds the tax once, twenty percent.')
  await expect(chat.locator('.msg-assistant')).not.toContainText('Say:')
  await expect.poll(() => voice.said).toEqual(['It adds the tax once, twenty percent.'])
  // While it is read (its sound is a minute long), the answer's own button stops it; then it reads all of it.
  await chat.getByRole('button', { name: 'Stop reading' }).click()
  await chat.getByRole('button', { name: 'Read aloud' }).click()
  await expect(chat.getByRole('button', { name: 'Stop reading' })).toBeVisible()
  // (The next sentence is asked for once this one sounds, no more ahead.)
  await expect.poll(() => voice.said.slice(1)).toEqual(['The total adds the tax once.', 'It is twenty percent.'])
  await chat.getByRole('button', { name: 'Stop reading' }).click()
  await expect(chat.getByRole('button', { name: 'Read aloud' })).toBeVisible()
})

test('Written down by: the panel says which writes, and why; the choice is KOLONİ’s, and what the card needs is asked for', async ({
  page,
}) => {
  const voice = await standIns(page, { here: false })
  await openFreshConversation(page)
  const by = (await voiceSettings(page)).getByRole('group', { name: 'Written down by' })
  const choice = by.getByRole('combobox', { name: 'Written down by' })
  await expect(choice).toHaveValue('auto')
  await expect(by.getByRole('status')).toHaveText(
    'The processor writes: what the graphics card needs is not downloaded.',
  )
  await by.getByRole('button', { name: 'Download: Writes down on the graphics card' }).click()
  await expect.poll(() => voice.asked).toContain('POST models/card')
  await choice.selectOption('Processor')
  await expect(by.getByRole('status')).toHaveText('The processor writes.')
  expect(voice.asked).toContain('PUT writer')
})

for (const theme of ['light', 'dark'] as const) {
  test(`in the ${theme} theme the voice controls, the Voice panel and what was said aloud stand out from what they are on (contrast 4.5 or more)`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.addInitScript(() =>
      localStorage.setItem('koloni-voice', JSON.stringify({ autoRead: true, mode: 'summary' })),
    )
    await standIns(page)
    await openFreshConversation(page)
    const chat = chatOf(page)
    await page.getByLabel('Message', { exact: true }).fill('how is the total worked out?')
    await chat.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(chat.locator('.msg-said')).toBeVisible({ timeout: 20_000 })
    await expect(page.locator('html')).not.toHaveClass(/theme-switching/)
    const low = async (root: ReturnType<Page['locator']>) =>
      (await root.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)
    expect(await low(chat.locator('.msg-list'))).toEqual([])
    const panel = await voiceSettings(page)
    expect((await panel.evaluate(contrasts)).length).toBeGreaterThanOrEqual(10)
    expect(await low(panel)).toEqual([])
  })
}

// Taken on request (KOLONI_SHOTS=1): runtime/shots/32a-*.png.
for (const theme of ['light', 'dark'] as const)
  test(`shots: talking with KOLONİ by voice, slice 32a, ${theme}`, async ({ page }) => {
    test.skip(!process.env.KOLONI_SHOTS, 'screenshots are taken with KOLONI_SHOTS=1')
    await page.setViewportSize({ width: 1440, height: 900 })
    const snap = (name: string) => shot(page, `32a-${name}-${theme}`)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.addInitScript(() =>
      localStorage.setItem(
        'koloni-voice',
        JSON.stringify({ autoRead: true, mode: 'summary', style: 'short and friendly' }),
      ),
    )
    const voice = await standIns(page, { sound: 60_000 })
    await openFreshConversation(page)
    const chat = chatOf(page)
    await chat.getByRole('button', { name: 'Talk', exact: true }).click()
    await expect(chat.getByRole('status').getByText('Listening')).toBeVisible()
    voice.hears.push({ said: [{ text: 'How is the total worked out?', over: false, order: '', unsure: false }] })
    await expect(chat.locator('.msg-said')).toBeVisible({ timeout: 20_000 })
    // (Being read: its sound is a minute long, so the answer's button is ■.)
    await expect(chat.getByRole('button', { name: 'Stop reading' })).toBeVisible()
    await settled(page)
    await snap('talking')
    await chat.getByRole('group', { name: 'Talk' }).getByRole('button', { name: 'End' }).click()
    await voiceSettings(page)
    await snap('voice-panel')
  })
