import { expect, test } from 'vitest'
import type { KnowledgeItem } from '../api/types'
import { guideParts, unframed } from './guideParts'
import { kindOf, sourceOf, topicOf } from './kind'
import { original, staleLine, when } from './words'

test('what is typed says what it is, as the server reads it', () => {
  const said = [
    ['docs.stripe.com/api', 'site', 'https://docs.stripe.com/api'],
    ['https://mlflow.org/docs/latest/', 'site', 'https://mlflow.org/docs/latest/'],
    ['örnek.com', 'site', 'https://örnek.com'],
    ['example.com/readme.md', 'site', 'https://example.com/readme.md'],
    ['github.com/pallets/click', 'repo', 'repo: https://github.com/pallets/click'],
    ['http://www.github.com/pallets/click', 'repo', 'repo: https://github.com/pallets/click'],
    ['github.com/pallets', 'site', 'https://github.com/pallets'],
    ['repo: https://github.com/pallets/click', 'repo', 'repo: https://github.com/pallets/click'],
    ['C:\\work\\my lib', 'folder', 'folder: C:\\work\\my lib'],
    ['D:/work', 'folder', 'folder: D:/work'],
    ['/home/me/lib', 'folder', 'folder: /home/me/lib'],
    ['folder: C:\\work', 'folder', 'folder: C:\\work'],
    ['docs/api.md', 'file', 'docs/api.md'],
    ['docs/', 'file', 'docs/'],
    ['README.md', 'file', 'README.md'],
    ['Fiyat listesi.pdf', 'file', 'Fiyat listesi.pdf'],
    ['stripe webhooks', 'topic', 'research: stripe webhooks'],
    ['node.js', 'topic', 'research: node.js'],
    ['  kargo kuralları 2.0 ', 'topic', 'research: kargo kuralları 2.0'],
    ['CI/CD for small teams', 'topic', 'research: CI/CD for small teams'],
  ]
  for (const [typed, kind, source] of said) {
    expect(sourceOf(typed), typed).toBe(source)
    expect(kindOf(source), typed).toBe(kind)
  }
})

test('a source is named after what it is, never with a name whose folder is taken', () => {
  const has = (...topics: string[]) => topics.map(topic => ({ knowledge: { topic } }) as KnowledgeItem)
  expect(topicOf('https://www.docs.stripe.com/api?v=2', [])).toBe('docs.stripe.com')
  expect(topicOf('https://docs.stripe.com/api', has('Docs Stripe com'))).toBe('docs.stripe.com/api')
  expect(topicOf('repo: https://github.com/pallets/click.git', [])).toBe('click')
  expect(topicOf('repo: https://github.com/pallets/code', [])).toBe('github.com/pallets/code')
  expect(topicOf('folder: C:\\work\\my lib\\', [])).toBe('my lib')
  expect(topicOf('docs/api.md', has('api.md'))).toBe('api.md 2')
  expect(topicOf('research: stripe webhooks', has('stripe webhooks', 'Stripe webhooks 2'))).toBe('stripe webhooks 3')
  expect(topicOf('code:', [])).toBe("This project's code")
  // Forty characters at most, cut or numbered.
  const long = `research: ${'kargo '.repeat(20)}`
  expect(topicOf(long, []).length).toBeLessThanOrEqual(40)
  expect(topicOf(long, has(topicOf(long, []))).length).toBeLessThanOrEqual(40)
  // A name with no letter its folder can hold is given one that has.
  expect(topicOf('research: 日本語', [])).toBe('Source 2')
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
