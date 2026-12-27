import { type ChangeEvent, useRef, useState } from 'react'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { sentRanges, typedInput } from './pastedMarks'

/**
 * What is typed on a card that waits, kept as its chat's message box keeps its own draft: in the store's `drafts`, with
 * what of it was pasted, so it is there on another page and back. Its card over with it not sent, it goes to that box.
 * `field`: which of a card's boxes ('' for its only one).
 */
export const cardKey = (chat: string, card: string, field = '') => `card:${chat}:${card}:${field}`

/** The boxes whose words are on their way: not sent yet, and not left behind either. */
const onWay = new Set<string>()

/** Sends the words of these boxes: they are dropped once the server took them, and stay where it did not - or where
 *  they were changed meanwhile, here or where the card is open too. */
export async function carry(boxes: string[], send: () => Promise<void>): Promise<void> {
  for (const box of boxes) onWay.add(box)
  const sent = useApp.getState().drafts
  try {
    await send()
    for (const box of boxes) if (useApp.getState().drafts[box] === sent[box]) useApp.getState().setDraft(box, '')
  } finally {
    for (const box of boxes) onWay.delete(box)
    // (Its card may have gone first: a refused answer's words have none to stay on.)
    keepOver(useApp.getState().conv)
  }
}

/** The cards with words typed on them, by their chat. */
export function typedCards(): { chat: string; card: string }[] {
  const { drafts } = useApp.getState()
  return Object.keys(drafts)
    .filter(key => key.startsWith('card:') && drafts[key].trim())
    .map(key => key.split(':'))
    .map(([, chat, card]) => ({ chat, card }))
}

/** Those of `state`'s chat no word can be given on any more: a question not asked, a plan decided. */
export function overCards(state: ConvState): string[] {
  const open = new Set([
    ...state.questions.filter(question => question.status === 'pending').map(question => question.id),
    ...state.runs.filter(run => run.plan?.status === 'proposed').map(run => run.id),
  ])
  const over = typedCards().filter(({ chat, card }) => chat === state.conversation.id && !open.has(card))
  return [...new Set(over.map(({ card }) => card))]
}

/** What is left on the cards of the open chat that are over goes to its message box. */
export function keepOver(conv: ConvState | null) {
  if (!conv) return
  const chat = conv.conversation.id
  for (const card of overCards(conv)) toBox(chat, card)
  // (A plan a newer message left behind can only be rejected: its other boxes are gone from its card.)
  for (const run of conv.runs.slice(0, -1))
    if (run.plan?.status === 'proposed') for (const field of ['edit', 'add']) toBox(chat, run.id, false, field)
}

/**
 * A card is over: what was typed on it and not sent goes after what is in its chat's message box, what was pasted still
 * marked as pasted. Whether there was any. `refused`: the answer it was sent with was not taken. `field`: that box alone.
 */
export function toBox(chat: string, card: string, refused = false, field = ''): boolean {
  const { drafts, setDraft } = useApp.getState()
  const left = Object.keys(drafts).filter(
    key => key.startsWith(cardKey(chat, card, field)) && drafts[key].trim() && (refused || !onWay.has(key)),
  )
  for (const key of left) {
    append(chat, key)
    setDraft(key, '')
  }
  return left.length > 0
}

function append(chat: string, from: string) {
  const { drafts, pastes, setDraft } = useApp.getState()
  let box = drafts[chat] ?? ''
  const add = (text: string, typed: boolean) => text && setDraft(chat, (box += text), typed)
  if (!box.trim()) setDraft(chat, (box = ''), true)
  else if (!box.endsWith('\n')) add('\n', true)
  const words = Array.from(drafts[from].trim())
  let at = 0
  for (const [start, end] of sentRanges(drafts[from], pastes[from] ?? [])) {
    add(words.slice(at, start).join(''), true)
    add(words.slice(start, end).join(''), false)
    at = end
  }
  add(words.slice(at).join(''), true)
}

/**
 * A card's box: its value and its handlers. `base`: what stands in it before the user changes it (a plan to edit): not
 * theirs, so not kept alone, and marked as pasted under what they change. `whole`: the draft, of the box's own value and
 * the draft before.
 */
export function useCardDraft(key: string, base = '', whole = (value: string, _was: string) => value) {
  const draft = useApp(s => s.drafts[key] ?? '')
  const setDraft = useApp(s => s.setDraft)
  const [changed, setChanged] = useState(!!draft)
  // (A paste's text arrives as the change after it, sometimes as typing.)
  const pasting = useRef(false)
  return {
    // (Typed in the same card open elsewhere, it is there: one draft.)
    value: changed || draft ? draft : base,
    set: (text: string) => {
      setChanged(true)
      setDraft(key, text, true)
    },
    on: {
      onPaste: () => void (pasting.current = true),
      onKeyDown: () => void (pasting.current = false),
      onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
        const typed = !pasting.current && typedInput((event.nativeEvent as InputEvent).inputType)
        pasting.current = false
        if (!changed && !draft) setDraft(key, base)
        setChanged(true)
        setDraft(key, whole(event.target.value, draft), typed)
      },
    },
  }
}
