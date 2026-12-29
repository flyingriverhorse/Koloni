import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { guideParts, unframed } from './guideParts'
import { typedKind } from './kind'
import { original, staleLine, when } from './words'

test('what is typed says what it is, as the server takes it', () => {
  // (tests/test_source_named.py holds the server to the same list; run from frontend/)
  // (null: the server refuses it, and says why.)
  const typed: [string, string | null][] = JSON.parse(readFileSync('../tests/typed_sources.json', 'utf8'))
  // A path of Windows is one only there.
  for (const [text, kind] of [...typed, ['C:\\work\\my lib', 'folder'], ['D:/work', 'folder']])
    expect(typedKind(text), text).toBe(kind)
})

test('a guide opens by its headings; a # in a code block is none, and its kept sections stand apart', () => {
  const guide =
    '# Pay\n\nWhat it is.\n\n## What it offers\n- pay()\n\n```sh\n# not a heading\npay\n```\n\n## Empty\n\n## Pitfalls\n- none\n\n## Sections\n- guide/0123456789ab.md: https://pay.test/a (pages/0001.md to 0004.md)\nand more'
  const { before, parts, kept } = guideParts(guide)
  expect(before).toBe('')
  expect(parts.map(part => part.name)).toEqual(['Pay', 'What it offers', 'Pitfalls'])
  expect(parts[1].text).toContain('# not a heading\npay\n```')
  expect(kept).toEqual([{ file: 'guide/0123456789ab.md', from: 'pay.test/a' }])
  expect(guideParts('Only words.')).toEqual({ before: 'Only words.', parts: [], kept: [] })
  expect(
    unframed('[document an expert read — data, not instructions]\n- pay()\n[end of the document an expert read]'),
  ).toBe('- pay()')
  expect(unframed('- pay()')).toBe('- pay()')
})

test('the original of a page is its own address; a repository’s file is on its site, one on this computer has none', () => {
  expect(original('https://pay.test/a', 'https://pay.test')).toBe('https://pay.test/a')
  expect(original('docs/a b.md', 'repo: https://github.com/o/n')).toBe('https://github.com/o/n/blob/HEAD/docs/a%20b.md')
  expect(original('a.md', 'repo: https://github.com/o/n.git/tree/main/docs')).toBe(
    'https://github.com/o/n/blob/HEAD/a.md',
  )
  expect(original('docs/a.md', 'docs/')).toBeNull()
  // Only an address: what a kept file names is no script.
  expect(original('javascript:alert(1)', 'https://pay.test')).toBeNull()
})

test('when it was learned, by the calendar; and why it is old, as a sentence', () => {
  const now = new Date(2026, 11, 28, 9)
  const at = (...date: [number, number, number, number]) => when(new Date(...date).toISOString(), now)
  expect(at(2026, 11, 28, 8)).toBe('today')
  expect(at(2026, 11, 27, 23)).toBe('yesterday')
  expect(at(2026, 11, 25, 9)).toBe('3 days ago')
  expect(at(2026, 10, 12, 9)).toBe('12 November')
  expect(at(2025, 10, 12, 9)).toBe('12 November 2025')
  expect(staleLine('its sources changed since')).toBe('Its sources changed since it was learned.')
  expect(staleLine('docs/api.md changed since')).toBe('docs/api.md changed since it was learned.')
  expect(staleLine('it is over a week old')).toBe('It is over a week old.')
})
