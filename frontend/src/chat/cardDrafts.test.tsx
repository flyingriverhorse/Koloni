import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test } from 'vitest'
import { useApp } from '../state/store'
import { cardKey, carry, useCardDraft } from './cardDrafts'

const box = cardKey('c', 'q')
function Field({ name, base }: { name: string; base?: string }) {
  const { value, on } = useCardDraft(box, base)
  return <input aria-label={name} value={value} {...on} />
}
const field = (name: string) => screen.getByLabelText(name)

test('one card open in two places has one draft: what is typed in one is in the other, and goes on there', async () => {
  render(
    <>
      <Field name="chat" base="the plan" />
      <Field name="work" base="the plan" />
    </>,
  )
  await userEvent.type(field('chat'), '!')
  expect(field('work')).toHaveValue('the plan!')
  await userEvent.type(field('work'), '?')
  expect(field('work')).toHaveValue('the plan!?')
  expect(field('chat')).toHaveValue('the plan!?')
})

test('what was sent is dropped; what was typed while it was on its way is kept', async () => {
  const { setDraft } = useApp.getState()
  const kept = () => useApp.getState().drafts[box] ?? ''
  setDraft(box, 'yes')
  await carry([box], async () => {})
  expect(kept()).toBe('')
  setDraft(box, 'yes')
  await carry([box], async () => setDraft(box, 'yes, and the phone too'))
  expect(kept()).toBe('yes, and the phone too')
})
