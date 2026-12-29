import { expect, test } from 'vitest'
import { jobOf, leavesOpen, openingOf } from './short'

test('a task’s job is its first line; a long one ends at a sentence, or between two words', () => {
  expect(jobOf('Review hello.py')).toBe('Review hello.py')
  expect(jobOf('\n## Fix the tests\n\n1. Read `app.py`.')).toBe('Fix the tests')
  const sentence = 'Make a page that lists our suppliers by name.'
  expect(jobOf(`${sentence} ${'It has to be read at a glance. '.repeat(3)}And so on and on and on.`)).toMatch(
    /^Make a page that lists our suppliers by name\..*glance\. …$/,
  )
  const long = jobOf('word '.repeat(60))
  expect(long).toMatch(/word…$/)
  expect(long.length).toBeLessThanOrEqual(121)
  // (no half of a mark is left behind)
  expect(jobOf(`Change \`${'a b '.repeat(60)}\` now`)).not.toContain('`')
})

test('a job is not a label, nor code; a cut is inside no emoji and at no “2.” or “e.g.”', () => {
  expect(jobOf('# Task\n\nFix the login')).toBe('Fix the login')
  expect(jobOf('Context:\n\nThe login fails.\nMore.')).toBe('The login fails.')
  expect(jobOf('```py\nraise Error\n```\nFind out why this is raised.')).toBe('Find out why this is raised.')
  expect(jobOf('Task\n')).toBe('Task')
  // nor who the agent is, nor what only leads up to a list
  expect(jobOf('You are the Coder.\n\nFix the login.')).toBe('Fix the login.')
  expect(jobOf(`You are the Coder. Fix the login. ${'More of it. '.repeat(12)}`)).toMatch(/^Fix the login\. More/)
  expect(jobOf('You are to fix the login.\nNow.')).toBe('You are to fix the login.')
  expect(jobOf('Goal:\n- Fix the login\n- Test it')).toBe('Fix the login')
  expect(jobOf('Your goal:\n\n1. Fix the login\n2. Test it')).toBe('Your goal: Fix the login')
  expect(jobOf(`${'a'.repeat(119)}👩‍👩‍👧 b`)).toBe(`${'a'.repeat(119)}…`)
  const step = 'Do the work in the order below, step by step: 1. read it all, 2. '
  expect(jobOf(step + 'write the page '.repeat(9))).toMatch(/2\. .*(write|the|page)…$/)
  expect(jobOf(`Use a table that everybody knows how to read, e.g. ${'one of ours '.repeat(9)}`)).toMatch(
    /e\.g\. one.*…$/,
  )
})

/** A report with this start, too long to be shown whole, and nothing open. */
const long = (start: string, end = '## Open work\nnothing') =>
  `${start}\n\n${'Now the details of it. '.repeat(40)}\n\n${end}`

test('a short report is shown whole; of a long one its first paragraph', () => {
  const all = 'I changed the login page.\n\n```\nexit 1\n```\n\n## Known problems\n3 of 40 tests fail'
  expect(openingOf(`${all}\n`)).toBe(all)
  expect(openingOf('')).toBe('')
  expect(openingOf(long('The page is there.\nOne number is missing.\n\nI read `a.csv`.'))).toBe(
    'The page is there.\nOne number is missing.',
  )
  expect(openingOf(long('**No** page was made.\n- why'))).toBe('**No** page was made.')
  // an endless one is cut, and says so
  const cut = openingOf(`${'A plain sentence of the report. '.repeat(40)}\n\n## Open work\nnothing`)
  expect(cut.length).toBeLessThanOrEqual(702)
  expect(cut).toMatch(/report\. …$/)
})

test('a paragraph that ends in ":" takes what follows it', () => {
  expect(openingOf(long('The page works, but:\n\n- the login fails\n- no test ran\n\nSo much for that.'))).toBe(
    'The page works, but:\n\n- the login fails\n- no test ran',
  )
  expect(openingOf(long('Here is my report:\n\nThe tests failed.\n\nMore.'))).toBe(
    'Here is my report:\n\nThe tests failed.',
  )
  expect(openingOf(long('**Here it is:**\n\n## Result\n\nAll 3 fail.\n\nMore.'))).toBe(
    'Here it is:\n\nResult\n\nAll 3 fail.',
  )
  expect(openingOf(long('It says:\n\n```\nexit 1\n```'))).toBe('It says:\n\n…')
})

test('what stands before a report’s first paragraph is not left out: it may say what went wrong', () => {
  expect(openingOf(long('## The tests failed: 3 of 40\n\nI changed the page.'))).toBe(
    'The tests failed: 3 of 40\n\nI changed the page.',
  )
  expect(openingOf(long('**Not done: the build is broken**\n\nThe page is there.'))).toBe(
    'Not done: the build is broken\n\nThe page is there.',
  )
  expect(openingOf(long('- Two tests fail,\n  in `a.py`\n\n- One is skipped\n\nThe rest passes.'))).toBe(
    '- Two tests fail,\n  in `a.py`\n- One is skipped\n\nThe rest passes.',
  )
  // "Done" says nothing; code or a table is not drawn there, and its place says so
  expect(openingOf(long('## Done\n> WARNING: the data is old\n\nIt works.'))).toBe(
    '> WARNING: the data is old\n\nIt works.',
  )
  expect(openingOf(long('```\nexit 1\n```\n\n| a | b |\n\n---\nIt works.'))).toBe('…\n\nIt works.')
})

test('a long answer with none of the headings (an agent sent on) is shown as far as there is room', () => {
  const said = openingOf(`I looked again.\n\nThree tests still fail.\n\n${'And so on. '.repeat(80)}`)
  expect(said).toMatch(/^I looked again\.\n\nThree tests still fail\.\n\nAnd so on\..* …$/)
})

test('a report says that something is open or failed where its headings for it hold more than nothing', () => {
  expect(leavesOpen('All is well.\n\n## Known problems\n3 of 40 tests fail')).toBe(true)
  expect(leavesOpen('## Open work\n\n**The March sums**\n\n## Known problems\nnone')).toBe(true)
  expect(leavesOpen('## Known problems: the login\n')).toBe(true)
  expect(leavesOpen('**Known problems**\n```\nexit 1\n```')).toBe(true)
  expect(leavesOpen('## Open work\n- nothing\n\n## Known problems\n*None.*\n\n## Findings\n- a bug')).toBe(false)
  expect(leavesOpen('## Open work\n\n## Done\nthe page')).toBe(false)
  expect(leavesOpen('It failed.')).toBe(false)
})
