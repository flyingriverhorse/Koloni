/**
 * Which characters of a message box were pasted (0.2.0): `[start, end)` ranges in code points over its value, kept
 * through every change of it. Which characters were pasted is a fact only the page knows - no pattern can tell a pasted
 * "push it" from a typed one. Sent with the message (`MessageIn.pasted`); the day's push question never quotes them.
 *
 * Pasted: a paste, a drop, a yank, an undo or redo that puts text back, and whatever the page puts into the box itself
 * (a quote, a suggestion, a fence). Typed: typing, IME composition, autocorrect, dictation. An edit inside pasted text,
 * or one that cuts into it, stays pasted (fail closed); typed right before or after a paste is typed - the server cuts a
 * paste into a line break of its own, so a typed piece never finishes a pasted sentence; a range deleted whole is gone.
 */
import { type ChangeEvent, useRef, useState } from 'react'

export type Range = [number, number]

/** What typing does (`InputEvent.inputType`): every other insert is pasted - one with no `inputType` too (a value a script
 *  set: fail closed). */
const TYPED = new Set([
  'insertText',
  'insertCompositionText',
  'insertFromComposition',
  'insertLineBreak',
  'insertParagraph',
  'insertReplacementText',
])

export const typedInput = (inputType: string | undefined) =>
  !!inputType && (TYPED.has(inputType) || inputType.startsWith('delete'))

/** A box's value with CRLF and a lone CR made LF - before any offset is measured: the server reads the same string. */
export const lf = (text: string) => text.replace(/\r\n?/g, '\n')

/**
 * Where `was` and `now` differ, in code points: the common start `at`, and where the edit ends in each.
 * shortcut: read from the values alone - typed X beside a pasted X, the typed copy deleted, reads as the pasted one
 * gone (the same characters: the paste counts as typed) - and identical characters beside a paste can lose its mark;
 * read the edit's own place (`selectionStart`) if that bites.
 */
function edit(was: string[], now: string[]) {
  let at = 0
  while (at < was.length && at < now.length && was[at] === now[at]) at++
  let end = 0
  const most = Math.min(was.length, now.length) - at
  while (end < most && was[was.length - 1 - end] === now[now.length - 1 - end]) end++
  return { at, wasEnd: was.length - end, nowEnd: now.length - end, by: now.length - was.length }
}

/** Ranges sorted, those that meet or overlap made one, empty ones gone. */
function merged(ranges: Range[]): Range[] {
  const out: Range[] = []
  for (const [start, end] of [...ranges].sort((a, b) => a[0] - b[0])) {
    const last = out[out.length - 1]
    if (start >= end) continue
    if (last && start <= last[1]) last[1] = Math.max(last[1], end)
    else out.push([start, end])
  }
  return out
}

/** `ranges` over `was`, once the value is `now`; `pasted`: the edit itself was pasted. */
export function shifted(was: string, now: string, ranges: Range[], pasted: boolean): Range[] {
  const { at, wasEnd, nowEnd, by } = edit(Array.from(was), Array.from(now))
  const kept = ranges.flatMap(([start, end]): Range[] => {
    // (an insertion exactly at a range's start or end is outside it: typed beside a paste is yours)
    if (end <= at) return [[start, end]]
    if (start >= wasEnd) return [[start + by, end + by]]
    // (deleted whole, or written over: what is there now was not pasted)
    if (at <= start && end <= wasEnd && wasEnd > at) return []
    return [[Math.min(start, at), Math.max(end + by, nowEnd)]]
  })
  return merged(pasted ? [...kept, [at, nowEnd]] : kept)
}

type Drafts = { drafts: Record<string, string>; pastes: Record<string, Range[]> }

/** A draft, and what of it was pasted, moved from box `from` to `to` (the chat made for it); none to move - carried
 *  already - and the words there stay. */
export function movedDraft(s: Drafts, from: string, to: string): Partial<Drafts> {
  if (!s.drafts[from]) return {}
  return {
    drafts: { ...s.drafts, [to]: s.drafts[from], [from]: '' },
    pastes: { ...s.pastes, [to]: s.pastes[from] ?? [], [from]: [] },
  }
}

const points = (text: string) => Array.from(text).length

/**
 * The ranges as the message is sent: `value` is `head` (the role's chip, not sent) and the words, sent trimmed after
 * `wrapper` - KOLONİ's own words, which count as pasted too.
 */
export function sentRanges(value: string, ranges: Range[], head = '', wrapper = ''): Range[] {
  const words = value.slice(head.length)
  const start = points(head) + points(words) - points(words.trimStart())
  const end = start + points(words.trim())
  const at = points(wrapper)
  const kept = ranges
    .map(([from, to]): Range => [Math.max(from, start) - start + at, Math.min(to, end) - start + at])
    .filter(([from, to]) => from < to)
  return merged(at ? [[0, at], ...kept] : kept)
}

/** A plain box of the user's words (Fix it's answer, a rough note) with what was pasted into it: its value, its handlers. */
export function usePastedBox() {
  const [box, setBox] = useState<{ value: string; ranges: Range[] }>({ value: '', ranges: [] })
  // A paste's text arrives as the change after it, sometimes as typing (`insertText`).
  const pasting = useRef(false)
  return {
    value: box.value,
    /** The ranges of the value trimmed, as it is sent. */
    sent: () => sentRanges(box.value, box.ranges),
    onPaste: () => void (pasting.current = true),
    /** Text pasted into another box that is this one's: put after what is here, marked as pasted. */
    paste: (text: string) =>
      setBox(was => {
        const value = was.value.trim() ? `${was.value.trimEnd()}\n${lf(text)}` : lf(text)
        return { value, ranges: shifted(was.value, value, was.ranges, true) }
      }),
    onKeyDown: () => void (pasting.current = false),
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      const value = lf(event.target.value)
      const typed = !pasting.current && typedInput((event.nativeEvent as InputEvent).inputType)
      pasting.current = false
      setBox(was => ({ value, ranges: shifted(was.value, value, was.ranges, !typed) }))
    },
  }
}
