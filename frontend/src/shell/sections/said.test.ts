import { expect, test } from 'vitest'
import { folderSaid } from './said'

test('the Project page says what of the project is kept in its folder', () => {
  const koloni = { rules_kept: false, rules: null, broken: [] }
  expect(folderSaid(koloni)).toBe('No setting of this project is kept in this folder.')
  expect(folderSaid({ ...koloni, rules_kept: true })).toBe(
    'Every agent here is given the rules in .koloni/rules.md, kept in this folder, in git.',
  )
})
