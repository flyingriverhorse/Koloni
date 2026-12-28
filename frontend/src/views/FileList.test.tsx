import { expect, test } from 'vitest'
import { foundRows } from './FileList'

test('the files found by name are one flat list, each with its folder - and marked as the tree marks it', () => {
  const tree = [{ id: 'src/a.py', path: 'koloni/src/a.py', title: 'src/a.py', meta: 'changed', mark: 'changed' }]
  expect(foundRows({ paths: ['src/a.py', 'a.txt'], more: false }, tree)).toEqual([
    { id: 'src/a.py', path: 'a.py', where: 'src', title: 'src/a.py', meta: 'changed', mark: 'changed' },
    { id: 'a.txt', path: 'a.txt', where: undefined, title: 'a.txt', meta: '', mark: undefined },
  ])
  expect(foundRows(undefined, tree)).toEqual([])
  expect(foundRows('failed', tree)).toEqual([])
})
