import { expect, test } from 'vitest'
import { jobOf, openingOf } from './short'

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
  expect(jobOf(`${'a'.repeat(119)}👩‍👩‍👧 b`)).toBe(`${'a'.repeat(119)}…`)
  const step = 'Do the work in the order below, step by step: 1. read it all, 2. '
  expect(jobOf(step + 'write the page '.repeat(9))).toMatch(/2\. .*(write|the|page)…$/)
  expect(jobOf(`Use a table that everybody knows how to read, e.g. ${'one of ours '.repeat(9)}`)).toMatch(
    /e\.g\. one.*…$/,
  )
})

test('a report’s opening is its first paragraph, whole', () => {
  expect(openingOf('The page is there.\nOne number is missing.\n\nI read `a.csv`.\n\n## Done\nx')).toBe(
    'The page is there.\nOne number is missing.',
  )
  expect(openingOf('**No** page was made.\n- why')).toBe('**No** page was made.')
  expect(openingOf('')).toBe('')
  const long = 'A plain sentence of the report. '.repeat(20).trim()
  expect(openingOf(long)).toBe(long)
  // an endless one is cut, and says so
  const cut = openingOf('A plain sentence of the report. '.repeat(40))
  expect(cut.length).toBeLessThanOrEqual(702)
  expect(cut).toMatch(/report\. …$/)
})

test('what stands before a report’s first paragraph is not left out: it may say what went wrong', () => {
  expect(openingOf('## The tests failed: 3 of 40\n\nI changed the page.')).toBe(
    'The tests failed: 3 of 40\n\nI changed the page.',
  )
  expect(openingOf('**Not done: the build is broken**\n\nThe page is there.')).toBe(
    'Not done: the build is broken\n\nThe page is there.',
  )
  expect(openingOf('> WARNING: the data is old\n\nThe page is there.')).toBe(
    'WARNING: the data is old\n\nThe page is there.',
  )
  expect(openingOf('- Two tests fail,\n  in `a.py`\n- One is skipped\n\nThe rest passes.')).toBe(
    'Two tests fail, in `a.py`\n\nOne is skipped\n\nThe rest passes.',
  )
  // "Done" says nothing; a list with no paragraph after it is all of it
  expect(openingOf('## Done\n- wrote a.py\n- ran it: 2 failed')).toBe('wrote a.py\n\nran it: 2 failed')
  // code or a table is not drawn there, and its place says so
  expect(openingOf('```\nexit 1\n```\n\nIt works.')).toBe('… It works.')
  expect(openingOf('| a | b |\n\n---\nIt works.')).toBe('… It works.')
})
