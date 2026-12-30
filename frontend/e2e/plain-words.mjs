// What the scripted model says in k-okunur.spec.ts: a long task and a long report, as real ones come - the plain sentences
// first, then the technical part and the three headings -, a note, and a second message whose agent leaves none.
const FIRST = 'Keep a list of our suppliers'
const THEN = 'Now the opening hours too'

export const TASK = `Make a page that lists our suppliers.

The owner orders by phone and looks a number up while the caller waits, so the list has to be read at a glance.

- Put it in \`suppliers.md\`, one supplier a line: name, phone, what they bring.
- Sort it by name. Keep the names as they are written on the invoices.
- Do not touch \`README.md\` or anything under \`docs/\`.

Run \`python -m pytest -q\` before you report, and say its exit code.`

export const REPORT = `There is a page now with your three suppliers, sorted by name, each with a phone number. The number of the bakery is missing: it stands on none of the invoices.

I read \`invoices/2026-11.csv\` and took each name as written there. The table is plain Markdown, so \`README.md\` can link to it.

\`\`\`
python -m pytest -q
4 passed in 0.31s
exit 0
\`\`\`

## Done
- \`suppliers.md\`: 3 rows (name, phone, brings), sorted with \`sorted(rows, key=str.casefold)\`

## Open work
nothing

## Known problems
- \`invoices/2026-10.csv\` is not valid UTF-8 (byte 0x92 at 1184); it was skipped
- the numbers were not called: whether each still answers is unknown. Two of them stand on invoices from before the spring, and one of those has moved since`

const NOTE = 'The suppliers are in **suppliers.md**. The bakery has no phone number yet.'
const HOURS = 'Your opening hours are on a page of their own now, a line for each day. Nothing is missing.'

/** The Coder's steps, by how many of its calls are answered. */
const CODER = {
  [TASK]: [
    [['post_note', { text: NOTE }]],
    [['write_file', { path: 'suppliers.md', content: '| Name | Phone |\n| --- | --- |\n| Aydin | 555 01 |\n' }]],
    REPORT,
  ],
  'Write the opening hours down.': [[['write_file', { path: 'hours.md', content: 'Mon 9-18\n' }]], HOURS],
}

/** The next step of a chat of this spec's - its calls, or words -; null for any other. */
export const plainWords = messages => {
  // (KOLONİ puts the earlier turn's notes to a message: its words are in it, not all of it)
  const holds = words => m => m.role === 'user' && String(m.content).includes(words)
  const first = messages.findLastIndex(holds(FIRST))
  const asked = Math.max(first, messages.findLastIndex(holds(THEN)))
  const task = Object.keys(CODER).find(one => messages.some(m => m.role === 'user' && String(m.content) === one))
  if (asked < 0 && !task) return null
  const answered = messages.slice(asked + 1).filter(m => m.role === 'tool').length
  if (task) {
    return CODER[task][answered] ?? CODER[task].at(-1)
  }
  if (answered) return 'It is ready, and waits for you to look at it.'
  const words = asked === first ? TASK : 'Write the opening hours down.'
  return [['spawn_agent', { role: 'Coder', task: words, background: false }]]
}
