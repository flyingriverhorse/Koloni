// Settings has no Save (26 Dec 2026): what is changed is saved at once, alone, with its Undo.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api } from '../../api/client'
import type { AppSettings } from '../../api/types'
import { useSettings } from '../../state/settings'
import { openSettings } from '../../test-settings'
import { Settings } from '../Settings'
import { SETTINGS } from './list'
import { change, LIMIT, useSaves } from './saves'

afterEach(() => vi.restoreAllMocks())

const nav = (name: string) =>
  userEvent.click(within(screen.getByRole('navigation', { name: 'Settings sections' })).getByRole('button', { name }))
const unfold = () => userEvent.click(screen.getByRole('button', { name: /^Rarely needed/ }))
const row = (key: string) => within(document.getElementById(`set-row-${key}`)!)
const toast = () => document.querySelector('.st-toast')
const undo = () => userEvent.click(screen.getByRole('button', { name: 'Undo' }))
const elsewhere = (over: Partial<AppSettings>) =>
  act(() => useSettings.setState({ settings: { ...useSettings.getState().settings!, ...over } }))

test('a change is saved at once, alone, and said with an Undo that takes back only it; there is no Save', async () => {
  const { sent } = await openSettings({ canary: false })
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  expect(sent).toEqual([['/settings', { new_chat_plan_first: 'plan' }]])
  expect(await screen.findByText('Saved. Before the work starts: Plan first')).toBeVisible()
  // (its row has the way back to the default too)
  expect(row('new_chat_plan_first').getByRole('button', { name: 'Back to Nothing' })).toBeVisible()
  await undo()
  expect(sent.at(-1)).toEqual(['/settings', { new_chat_plan_first: 'off' }])
  expect(await screen.findByText('Before the work starts is back to Nothing.')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  expect(screen.getByRole('radio', { name: 'Nothing' })).toBeChecked()
  expect(useSettings.getState().settings!.canary).toBe(false)
})

test('Undo is not there once the setting was changed again elsewhere; one that raced with that leaves it as it is', async () => {
  const { sent, kept } = await openSettings()
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  await screen.findByText(/^Saved\./)
  // Changed on another page whose word has not come yet: read again first, and nothing is sent.
  kept['/settings'] = { ...(kept['/settings'] as AppSettings), new_chat_plan_first: 'spec' }
  await undo()
  expect(await screen.findByText('Before the work starts was changed again since, so it stays as it is.')).toBeVisible()
  expect(sent).toHaveLength(1)
  expect(screen.getByRole('radio', { name: 'Spec and plan' })).toBeChecked()
  // And one whose word came: nothing to take back.
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  await screen.findByRole('button', { name: 'Undo' })
  elsewhere({ new_chat_plan_first: 'off' })
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
})

test('a save refused shows the old value again, says why on the row, in the toast and on the section, and can be tried again', async () => {
  const { sent, refuse } = await openSettings()
  refuse['/settings'] = 'the disk is full'
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Not saved. Before the work starts: the disk is full')
  expect(screen.getByRole('radio', { name: 'Nothing' })).toBeChecked()
  expect(row('new_chat_plan_first').getByText(/^Not saved: the disk is full\. You chose Plan first\./)).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Undo' })).toBeNull()
  await nav('Voice')
  expect(screen.getByRole('button', { name: 'How agents work' })).toHaveAccessibleDescription('Something is not saved')
  await nav('How agents work')
  refuse['/settings'] = undefined
  await userEvent.click(row('new_chat_plan_first').getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('Saved. Before the work starts: Plan first')).toBeVisible()
  expect(screen.getByRole('radio', { name: 'Plan first' })).toBeChecked()
  expect(sent).toHaveLength(2)
})

test('what was typed in a field whose save is refused is not lost: it is said, and sent again as it was', async () => {
  const { sent, refuse } = await openSettings()
  refuse['/answer-in'] = 'KOLONİ does not answer'
  await userEvent.type(screen.getByLabelText('Answer in'), 'Brazilian Portuguese{Enter}')
  expect(await row('answer_in').findByText(/You chose Brazilian Portuguese\./)).toBeVisible()
  expect(screen.getByLabelText('Answer in')).toHaveValue('')
  refuse['/answer-in'] = undefined
  await userEvent.click(row('answer_in').getByRole('button', { name: 'Try again' }))
  expect(await screen.findByText('Saved. Answer in: Brazilian Portuguese')).toBeVisible()
  expect(screen.getByLabelText('Answer in')).toHaveValue('Brazilian Portuguese')
  expect(sent.at(-1)).toEqual(['/answer-in', { answer_in: 'Brazilian Portuguese' }])
})

test('two quick changes both hold: each is shown as it is made, sent alone, one after the other; one refused does not take the other with it', async () => {
  const { sent, kept } = await openSettings()
  const answers: ((value?: unknown) => void)[] = []
  vi.spyOn(api, 'patch').mockImplementation(async (path, body) => {
    sent.push([path, body as object])
    const why = await new Promise(resolve => answers.push(resolve))
    if (why) throw why
    return (kept['/settings'] = { ...(kept['/settings'] as object), ...(body as object) }) as never
  })
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  await userEvent.click(screen.getByRole('radio', { name: 'Spec and plan' }))
  await nav('When you’re asked')
  await userEvent.click(screen.getByRole('switch', { name: 'A judge looks at commands' }))
  expect(screen.getByRole('region', { name: 'Settings' })).toHaveAttribute('aria-busy', 'true')
  expect(screen.getByRole('switch', { name: 'A judge looks at commands' })).not.toBeChecked()
  await waitFor(() => expect(answers).toHaveLength(1))
  await act(async () => answers[0]())
  await waitFor(() => expect(answers).toHaveLength(2))
  // (the older answer is here: the newer choice is still the one shown)
  await nav('How agents work')
  expect(screen.getByRole('radio', { name: 'Spec and plan' })).toBeChecked()
  await act(async () => answers[1](new Error('no')))
  await waitFor(() => expect(answers).toHaveLength(3))
  expect(screen.getByRole('radio', { name: 'Plan first' })).toBeChecked()
  await act(async () => answers[2]())
  await waitFor(() => expect(screen.getByRole('region', { name: 'Settings' })).toHaveAttribute('aria-busy', 'false'))
  expect(sent.map(([, body]) => body)).toEqual([
    { new_chat_plan_first: 'plan' },
    { new_chat_plan_first: 'spec' },
    { full_auto_judge: false },
  ])
  expect(useSettings.getState().settings).toMatchObject({ new_chat_plan_first: 'plan', full_auto_judge: false })
})

test('a field is saved on Enter or as it is left, not at each letter; left as it was, nothing is sent', async () => {
  const { sent } = await openSettings()
  await nav('Limits and money')
  const budget = screen.getByLabelText('Monthly budget')
  await userEvent.type(budget, '12,5')
  expect(sent).toEqual([])
  await userEvent.keyboard('{Enter}')
  expect(sent).toEqual([['/settings', { monthly_budget: 12.5 }]])
  await waitFor(() => expect(budget).toHaveValue('12.5'))
  await userEvent.type(screen.getByLabelText('Tokens one message’s work may take'), '50,000')
  await userEvent.tab()
  expect(sent.at(-1)).toEqual(['/settings', { turn_token_limit: 50000 }])
  await userEvent.click(budget)
  await userEvent.tab()
  expect(sent).toHaveLength(2)
})

test('typed in a field, then a button pressed: both are saved, the field first - its own + goes on from what was typed', async () => {
  const { sent } = await openSettings()
  await nav('When you’re asked')
  const minutes = screen.getByLabelText('It goes on after')
  await userEvent.clear(minutes)
  await userEvent.type(minutes, '20')
  await userEvent.click(screen.getByRole('switch', { name: 'Show a desktop notification' }))
  expect(sent).toEqual([
    ['/settings', { away_minutes: 20 }],
    ['/settings', { notify_desktop: true }],
  ])
  await userEvent.clear(minutes)
  await userEvent.type(minutes, '40')
  await userEvent.click(screen.getByRole('button', { name: 'More: It goes on after' }))
  expect(sent.slice(2)).toEqual([
    ['/settings', { away_minutes: 40 }],
    ['/settings', { away_minutes: 45 }],
  ])
  // Another section pressed, or Settings closed: saved too.
  await userEvent.clear(minutes)
  await userEvent.type(minutes, '10')
  await nav('Voice')
  expect(sent.at(-1)).toEqual(['/settings', { away_minutes: 10 }])
})

test('a field typed in as Settings closes is saved', async () => {
  const { sent, unmount } = await openSettings()
  await userEvent.type(screen.getByLabelText('Answer in'), 'Türkçe')
  unmount()
  await waitFor(() => expect(sent).toEqual([['/answer-in', { answer_in: 'Türkçe' }]]))
})

test('a press that is no click - a list opened, a press let go elsewhere - still saves the field it left', async () => {
  const { sent } = await openSettings()
  const language = screen.getByLabelText('Answer in')
  await userEvent.type(language, 'English')
  fireEvent.pointerDown(document.body)
  fireEvent.blur(language)
  expect(sent).toEqual([])
  await waitFor(() => expect(sent).toEqual([['/answer-in', { answer_in: 'English' }]]))
  fireEvent.pointerUp(document.body)
})

test('a value that cannot be is not saved: the row says so and the rule, what was typed stays - in another section and back - and its folded part stays open', async () => {
  const { sent } = await openSettings()
  await unfold()
  const compact = screen.getByLabelText('Summarise a long context at')
  await userEvent.clear(compact)
  await userEvent.type(compact, '96')
  expect(screen.queryByText(/Not saved/)).toBeNull() // (not while it is typed)
  await userEvent.tab()
  expect(await screen.findByText('Not saved. A whole number from 50 to 95.')).toBeVisible()
  expect(compact).toBeInvalid()
  expect(compact).toHaveAccessibleDescription(/^Not saved\. A whole number from 50 to 95\. For every project:/)
  await userEvent.click(screen.getByRole('button', { name: /^Rarely needed/ }))
  expect(compact).toBeVisible()
  await nav('Voice')
  expect(screen.getByRole('button', { name: 'How agents work' })).toHaveAccessibleDescription('Something is not saved')
  await nav('How agents work')
  expect(screen.getByLabelText('Summarise a long context at')).toHaveValue('96')
  expect(sent).toEqual([])
  await userEvent.clear(screen.getByLabelText('Summarise a long context at'))
  await userEvent.type(screen.getByLabelText('Summarise a long context at'), '90{Enter}')
  expect(sent).toEqual([['/compaction', { compact_at: 90 }]])
  expect(screen.queryByText(/^Not saved/)).toBeNull()
})

test('a field changed elsewhere shows its new value - unless it is typed in, and what was typed is the one thing sent', async () => {
  const { sent } = await openSettings()
  await nav('Limits and money')
  await userEvent.type(screen.getByLabelText('Monthly budget'), '50')
  elsewhere({ turn_token_limit: 9000, monthly_budget: 20 })
  expect(screen.getByLabelText('Monthly budget')).toHaveValue('50')
  expect(screen.getByLabelText('Tokens one message’s work may take')).toHaveValue('9,000')
  await userEvent.keyboard('{Enter}')
  expect(sent).toEqual([['/settings', { monthly_budget: 50 }]])
})

const QUESTION = 'Use Full access in every chat you start?'
const asked = () => screen.getByRole('alertdialog', { name: QUESTION })

// (Chrome's scrollIntoView gives a promise: handed to React as an effect's clean-up, answering the question emptied the
// whole page. jsdom has none.)
beforeEach(() => {
  Element.prototype.scrollIntoView = (() => Promise.resolve()) as unknown as Element['scrollIntoView']
})
afterEach(() => {
  Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
})

test('Full access asks first, the no in focus: No and Escape change nothing, Yes saves it', async () => {
  const { sent } = await openSettings()
  const full = () => screen.getByRole('radio', { name: 'Full access' })
  await userEvent.click(full())
  expect(asked()).toHaveAccessibleDescription(/agents can push, send and delete as you can/)
  expect(within(asked()).getByRole('button', { name: 'Keep Full auto' })).toHaveFocus()
  expect(full()).not.toBeChecked()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(screen.getByRole('radio', { name: 'Full auto' })).toHaveFocus()
  await userEvent.click(full())
  await userEvent.click(within(asked()).getByRole('button', { name: 'Keep Full auto' }))
  expect(sent).toEqual([])
  await userEvent.click(full())
  await userEvent.click(within(asked()).getByRole('button', { name: 'Use Full access' }))
  expect(sent).toEqual([['/settings', { new_chat_mode: 'full_access' }]])
  expect(await screen.findByText('Saved. Permission level: Full access')).toBeVisible()
  // (each time, not once in this browser)
  await userEvent.click(screen.getByRole('radio', { name: 'Full auto' }))
  await userEvent.click(full())
  expect(asked()).toBeVisible()
})

test('Full access asks from a search, from What I changed, from Undo - where its row is not shown too - and from Try again', async () => {
  const { sent, refuse } = await openSettings({ new_chat_mode: 'full_access' })
  await userEvent.type(screen.getByRole('searchbox', { name: 'Find a setting' }), 'permission level')
  await userEvent.click(screen.getByRole('radio', { name: 'Full auto' }))
  await screen.findByText(/^Saved\./)
  await userEvent.click(screen.getByRole('radio', { name: 'Full access' }))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Keep Full auto' }))
  // Undo, from another section: the page goes to the row, and it is asked there.
  await nav('Voice')
  await undo()
  expect(asked()).toBeVisible()
  expect(screen.getByRole('button', { name: 'How agents work' })).toHaveAttribute('aria-current', 'true')
  expect(sent).toHaveLength(1)
  refuse['/settings'] = 'no'
  await userEvent.click(within(asked()).getByRole('button', { name: 'Use Full access' }))
  refuse['/settings'] = undefined
  await userEvent.click(await row('new_chat_mode').findByRole('button', { name: 'Try again' }))
  expect(asked()).toBeVisible()
  await userEvent.click(within(asked()).getByRole('button', { name: 'Use Full access' }))
  await screen.findByText('Saved. Permission level: Full access')
  await userEvent.click(screen.getByRole('button', { name: /^What I changed/ }))
  await userEvent.click(screen.getByRole('radio', { name: 'Full auto' }))
  // (now a default: gone from the list, and its Undo still asks)
  await waitFor(() => expect(screen.queryByRole('radio')).toBeNull())
  await undo()
  expect(asked()).toBeVisible()
})

// (Where the first save stands as the second is chosen: on its way; told by the server's event, its answer still to come.)
test.each([false, true])(
  'Full access, then Full auto before that save is through (already told of it: %s): both go, the last one holds',
  async told => {
    const { sent, kept } = await openSettings()
    const answers: (() => void)[] = []
    vi.mocked(api.patch).mockImplementation(async (path, body) => {
      sent.push([path, body as object])
      const answer = (kept['/settings'] = { ...(kept['/settings'] as AppSettings), ...(body as object) })
      await new Promise<void>(resolve => answers.push(resolve))
      return answer as never
    })
    await userEvent.click(screen.getByRole('radio', { name: 'Full access' }))
    await userEvent.click(within(asked()).getByRole('button', { name: 'Use Full access' }))
    await userEvent.click(screen.getByRole('button', { name: /^What I changed/ }))
    if (told) elsewhere({ new_chat_mode: 'full_access' })
    await userEvent.click(screen.getByRole('radio', { name: 'Full auto' }))
    // (gone from the list at once, and not back as the first one's answer comes)
    expect(screen.queryByRole('radio')).toBeNull()
    await act(async () => answers[0]())
    expect(screen.queryByRole('radio')).toBeNull()
    await waitFor(() => expect(answers).toHaveLength(2))
    await act(async () => answers[1]())
    expect(await screen.findByText('Saved. Permission level: Full auto')).toBeVisible()
    expect(screen.queryByRole('radio')).toBeNull()
    expect(sent.map(([, body]) => body)).toEqual([{ new_chat_mode: 'full_access' }, { new_chat_mode: 'full_auto' }])
    expect(useSettings.getState().settings!.new_chat_mode).toBe('full_auto')
  },
)

test('where KOLONİ runs as administrator Full access is not offered, and the row says why', async () => {
  const { sent } = await openSettings({ elevated: true })
  expect(screen.getByRole('radio', { name: 'Full access' })).toBeDisabled()
  expect(screen.getByText(/Full access: Not offered while KOLONİ runs as administrator/)).toBeVisible()
  expect(sent).toEqual([])
})

test('a setting that could not be read is off and says why, and is read again; the settings themselves too', async () => {
  const { kept } = await openSettings()
  await unfold()
  expect(toast()).toBeNull()
  const page = document.body
  const read = vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
    if (path === '/compaction' || path === '/settings') throw new Error('down')
    return (kept[path] ?? []) as never
  })
  await act(async () => {
    const { readOwn, useOwn } = await import('./now')
    useOwn.setState(s => ({ read: { ...s.read, '/compaction': undefined } }))
    await readOwn('/compaction')
  })
  expect(screen.getByLabelText('Summarise a long context at')).toBeDisabled()
  expect(row('compact_at').getByRole('alert')).toHaveTextContent('It could not be read: down.')
  read.mockImplementation(async (path: string) => (kept[path] ?? []) as never)
  await userEvent.click(row('compact_at').getByRole('button', { name: 'Try again' }))
  expect(screen.getByLabelText('Summarise a long context at')).toHaveValue('75')
  read.mockRejectedValue(new Error('down'))
  act(() => useSettings.setState({ settings: null }))
  expect(await within(page).findByRole('alert')).toHaveTextContent('The settings could not be read: down')
  read.mockImplementation(async (path: string) => (kept[path] ?? []) as never)
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(await screen.findByRole('radio', { name: 'Nothing' })).toBeChecked()
})

test('Undo pressed with something typed in another field takes back what it names, and the typed is saved too', async () => {
  const { sent } = await openSettings()
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  await screen.findByRole('button', { name: 'Undo' })
  await userEvent.type(screen.getByLabelText('Answer in'), 'Turkish')
  await undo()
  await waitFor(() =>
    expect(sent.slice(1)).toEqual([
      ['/answer-in', { answer_in: 'Turkish' }],
      ['/settings', { new_chat_plan_first: 'off' }],
    ]),
  )
  expect(await screen.findByText('Before the work starts is back to Nothing.')).toBeVisible()
  expect(screen.getByLabelText('Answer in')).toHaveValue('Turkish')
  expect(screen.getByRole('radio', { name: 'Nothing' })).toBeChecked()
})

test('an Undo takes back what it named as the press began, though another save is said before the press ends', async () => {
  const { sent } = await openSettings()
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  const button = await screen.findByRole('button', { name: 'Undo' })
  const user = userEvent.setup()
  await user.pointer({ target: button, keys: '[MouseLeft>]' })
  await act(async () =>
    change(
      SETTINGS.find(one => one.key === 'full_auto_judge')!,
      false,
    ),
  )
  expect(await screen.findByText('Saved. A judge looks at commands: off')).toBeVisible()
  await user.pointer({ target: button, keys: '[/MouseLeft]' })
  await waitFor(() => expect(sent.at(-1)).toEqual(['/settings', { new_chat_plan_first: 'off' }]))
  // (From the keyboard: what it says as it is pressed.)
  await userEvent.click(screen.getByRole('radio', { name: 'Spec and plan' }))
  await screen.findByText('Saved. Before the work starts: Spec and plan')
  screen.getByRole('button', { name: 'Undo' }).focus()
  await userEvent.keyboard('{Enter}')
  await waitFor(() => expect(sent.at(-1)).toEqual(['/settings', { new_chat_plan_first: 'off' }]))
})

test('"Use Full access" pressed with something typed in another field sets both; another setting changed leaves the question', async () => {
  const { sent } = await openSettings()
  await userEvent.click(screen.getByRole('radio', { name: 'Full access' }))
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  await screen.findByText(/^Saved\./)
  expect(asked()).toBeVisible()
  await userEvent.type(screen.getByLabelText('Answer in'), 'Turkish')
  await userEvent.click(within(asked()).getByRole('button', { name: 'Use Full access' }))
  await waitFor(() =>
    expect(sent.slice(1)).toEqual([
      ['/answer-in', { answer_in: 'Turkish' }],
      ['/settings', { new_chat_mode: 'full_access' }],
    ]),
  )
  expect(screen.queryByRole('alertdialog')).toBeNull()
})

test('closed and opened again, Settings has no old question and no old Undo; what was not saved is still said', async () => {
  const { refuse, unmount } = await openSettings()
  refuse['/answer-in'] = 'no'
  await userEvent.type(screen.getByLabelText('Answer in'), 'Turkish{Enter}')
  await row('answer_in').findByText(/You chose Turkish\./)
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  await screen.findByRole('button', { name: 'Undo' })
  await userEvent.click(screen.getByRole('radio', { name: 'Full access' }))
  unmount()
  expect(useSaves.getState()).toMatchObject({ asking: null, said: null })
  render(<Settings project={null} desktopAvailable onClose={vi.fn()} onPage={vi.fn()} />)
  expect(row('answer_in').getByText(/You chose Turkish\./)).toBeVisible()
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(toast()).toBeNull()
})

test('a save that is never answered ends as not saved and the next one goes; answered after all, the page says what is kept', async () => {
  const { sent, kept } = await openSettings()
  vi.useFakeTimers()
  try {
    const settle = () => act(() => vi.advanceTimersByTimeAsync(0))
    let answer = () => {}
    vi.mocked(api.patch).mockImplementationOnce(async (path, body) => {
      sent.push([path, body as object])
      // (As it stood when it was kept: what is saved after it is not in it.)
      const late = { ...(kept['/settings'] as AppSettings), ...(body as object) }
      await new Promise<void>(resolve => (answer = resolve))
      return late as never
    })
    fireEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
    fireEvent.click(screen.getByRole('button', { name: 'When you’re asked' }))
    fireEvent.click(screen.getByRole('switch', { name: 'A judge looks at commands' }))
    await settle()
    expect(sent).toHaveLength(1)
    await act(() => vi.advanceTimersByTimeAsync(LIMIT))
    expect(sent.at(-1)).toEqual(['/settings', { full_auto_judge: false }])
    fireEvent.click(screen.getByRole('button', { name: 'How agents work' }))
    const why = 'Not saved: KOLONİ has not answered for 15 seconds. You chose Plan first.'
    expect(row('new_chat_plan_first').getByText(new RegExp(`^${why}`))).toBeVisible()
    expect(row('new_chat_plan_first').getByRole('button', { name: 'Try again' })).toBeVisible()
    expect(screen.getByRole('radio', { name: 'Nothing' })).toBeChecked()

    kept['/settings'] = { ...(kept['/settings'] as AppSettings), new_chat_plan_first: 'plan' }
    answer()
    await settle()
    expect(screen.getByRole('radio', { name: 'Plan first' })).toBeChecked()
    expect(screen.queryByText(/^Not saved/)).toBeNull()
    expect(screen.getByText('Saved. Before the work starts: Plan first')).toBeVisible()
    // (the late answer was older than the judge's: read again, it is off as it was set)
    expect(useSettings.getState().settings).toMatchObject({ full_auto_judge: false, new_chat_plan_first: 'plan' })
  } finally {
    vi.useRealTimers()
  }
})

test('Escape in a field drops what is typed, a wrong value too, and nothing else: no page, no question goes', async () => {
  const { sent } = await openSettings()
  const outside = vi.fn()
  window.addEventListener('keydown', outside)
  await userEvent.click(screen.getByRole('radio', { name: 'Full access' }))
  await unfold()
  const compact = screen.getByLabelText('Summarise a long context at')
  await userEvent.clear(compact)
  await userEvent.type(compact, '96{Enter}')
  expect(screen.getByText('Not saved. A whole number from 50 to 95.')).toBeVisible()
  outside.mockClear()
  await userEvent.keyboard('{Escape}')
  expect(outside).not.toHaveBeenCalled()
  expect(compact).toHaveValue('75')
  expect(compact).toHaveFocus()
  expect(screen.queryByText(/^Not saved/)).toBeNull()
  expect(asked()).toBeVisible()
  await userEvent.tab()
  expect(sent).toEqual([])
  window.removeEventListener('keydown', outside)
})

test('a refusal is an alert of its own even after a note; it has one full stop, and as administrator no "Try again"', async () => {
  const { refuse } = await openSettings({ new_chat_mode: 'full_access' })
  await userEvent.click(screen.getByRole('radio', { name: 'Full auto' }))
  const note = await screen.findByText('Saved. Permission level: Full auto')
  expect(note).toHaveAttribute('role', 'status')
  refuse['/settings'] = 'The disk is full.'
  await userEvent.click(screen.getByRole('radio', { name: 'Plan first' }))
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('Not saved. Before the work starts: The disk is full.')
  expect(alert).not.toBe(note)
  expect(
    row('new_chat_plan_first').getByText(/^Not saved: The disk is full\. You chose Plan first\.(?! \.)/),
  ).toBeVisible()
  // Administrator since: the Undo of Full auto cannot be, and nothing offers it again.
  refuse['/settings'] = undefined
  await userEvent.click(row('new_chat_plan_first').getByRole('button', { name: 'Try again' }))
  await screen.findByText('Saved. Before the work starts: Plan first')
  elsewhere({ elevated: true })
  const level = SETTINGS.find(one => one.key === 'new_chat_mode')!
  act(() => change(level, 'full_access'))
  expect(row('new_chat_mode').getByText(/^Not saved: Not offered while KOLONİ runs as administrator/)).toBeVisible()
  expect(row('new_chat_mode').queryByRole('button', { name: 'Try again' })).toBeNull()
})
