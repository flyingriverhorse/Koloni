import { expect, test } from 'vitest'
import { jobOf, openingOf } from './short'

test('a task’s job is its first line; a long one ends at a sentence, or between two words', () => {
  expect(jobOf('Review hello.py')).toBe('Review hello.py')
  expect(jobOf('\n## Fix the tests\n\n1. Read `app.py`.')).toBe('Fix the tests')
  const sentence = 'Make a page that lists our suppliers by name.'
  expect(jobOf(`${sentence} ${'It has to be read at a glance. '.repeat(3)}And so on and on and on.`)).toMatch(
    /^Make a page that lists our suppliers by name\..*glance\.$/,
  )
  const long = jobOf('word '.repeat(60))
  expect(long).toMatch(/word…$/)
  expect(long.length).toBeLessThanOrEqual(121)
  // (no half of a mark is left behind)
  expect(jobOf(`Change \`${'a b '.repeat(60)}\` now`)).not.toContain('`')
})

test('a report’s opening is its first paragraph: no heading, code, list or table', () => {
  expect(openingOf('The page is there.\nOne number is missing.\n\nI read `a.csv`.\n\n## Done\nx')).toBe(
    'The page is there.\nOne number is missing.',
  )
  expect(openingOf('**Summary**\n\n## Done\n```\nexit 0\n```\n- one\n  more of it\n| a | b |\n\nIt works.')).toBe(
    'It works.',
  )
  expect(openingOf('**No** page was made.\n- why')).toBe('**No** page was made.')
  // with no such paragraph, its first line that says something
  expect(openingOf('## Done\n- wrote a.py\n- ran it')).toBe('wrote a.py')
  expect(openingOf('')).toBe('')
  // an endless one is cut at a sentence
  const long = openingOf('A plain sentence of the report. '.repeat(40))
  expect(long.length).toBeLessThanOrEqual(360)
  expect(long).toMatch(/report\.$/)
})
