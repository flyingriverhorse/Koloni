import { expect, test } from 'vitest'
import { DID, parseDid } from './didLine'

const HEAD = "What it did, from KOLONİ's record: "

// Every form ledger.did writes (app/checked/ledger.py `did`, `_last_test`, `_quoted`).
test('the line the user saw reads into its parts, the names and command unquoted', () => {
  const line =
    HEAD +
    'read 4 files, wrote 3 ("docs/user_guide/hyperparameter_tuning.md", "docs/guides/sklearn_migration.md", "changelog/0.9.x.md"), ran 1 command, last test run passed ("C:\\\\Users\\\\Murat\\\\Desktop\\\\Skyulf\\\\.venv\\\\Scripts\\\\python.exe -m p…", exit 0: checked already - no need to run it again), 0 web.'
  expect(parseDid(line)).toEqual({
    under: null,
    read: 4,
    wrote: {
      count: 3,
      names: ['docs/user_guide/hyperparameter_tuning.md', 'docs/guides/sklearn_migration.md', 'changelog/0.9.x.md'],
      more: 0,
    },
    ran: { count: 1, failed: 0 },
    test: {
      verdict: 'passed',
      how: null,
      command: 'C:\\Users\\Murat\\Desktop\\Skyulf\\.venv\\Scripts\\python.exe -m p…',
      note: 'exit 0: checked already - no need to run it again',
    },
    web: 0,
  })
})

test('the agents it opened, one file, more names than shown, failed commands', () => {
  const did = parseDid(
    'What it did (with the 1 agent it opened), from KOLONİ\'s record: read 1 file, wrote 5 ("a.py", "b, c.py", "d \\"e\\").py", +2 more), ran 3 commands (2 failed), 2 web.',
  )
  expect(did?.under).toBe('with the 1 agent it opened')
  expect(did?.read).toBe(1)
  expect(did?.wrote).toEqual({ count: 5, names: ['a.py', 'b, c.py', 'd "e").py'], more: 2 })
  expect(did?.ran).toEqual({ count: 3, failed: 2 })
  expect(did?.web).toBe(2)
  expect(parseDid("What it did (with the 2 agents it opened), from KOLONİ's record: wrote 0.")?.under).toBe(
    'with the 2 agents it opened',
  )
})

test.each([
  ['last test run passed', { verdict: 'passed', how: null, command: null, note: null }],
  ['last test run failed (exit 1)', { verdict: 'failed', how: 'exit 1', command: null, note: null }],
  ['last test run failed (exit -1)', { verdict: 'failed', how: 'exit -1', command: null, note: null }],
  [
    'last test run failed (no exit code reported)',
    { verdict: 'failed', how: 'no exit code reported', command: null, note: null },
  ],
  [
    'last test run: no verdict (its exit was masked)',
    { verdict: 'none', how: 'its exit was masked', command: null, note: null },
  ],
  [
    'last test run: no exit code reported',
    { verdict: 'none', how: 'no exit code reported', command: null, note: null },
  ],
])('the last test run: %s', (said, test) => {
  expect(parseDid(`${HEAD}ran 2 commands, ${said}, 0 web.`)?.test).toEqual(test)
})

test('parts left out where they are not on record (`seen` false): only what is known', () => {
  expect(parseDid(`${HEAD}wrote 1 ("x.md").`)).toEqual({
    under: null,
    read: null,
    wrote: { count: 1, names: ['x.md'], more: 0 },
    ran: null,
    test: null,
    web: null,
  })
  expect(parseDid(`${HEAD}read 0 files, wrote 0, ran 0 commands, 0 web.`)?.ran).toEqual({ count: 0, failed: 0 })
})

test.each([
  // The wordings the page met before it was read (no full stop; a made-up part), and future ones.
  `${HEAD}read 2 files, wrote 1 ("setup.md"), ran 0 commands`,
  `${HEAD}read 1 file, wrote 2 ("a.md"), ran 1 command, last the one that ran the whole suite.`,
  `${HEAD}.`,
  `${HEAD}wrote 1, read 2 files.`, // (out of order)
  `${HEAD}read 2 files, read 2 files.`,
  `${HEAD}read 2 files,  wrote 0.`,
  `${HEAD}wrote 1 ("unclosed.`,
  `${HEAD}read 2 files, 3 browsers.`,
  'What it did: read 2 files.',
])("a line not in `did`'s wording is not read: %s", line => {
  expect(parseDid(line)).toBeNull()
})

test('DID finds the line in a message, on a line of its own', () => {
  const content = `Coder finished.\n\nDone.\n\n${HEAD}read 1 file, 0 web.`
  expect(content.match(DID)?.[0]).toBe(`${HEAD}read 1 file, 0 web.`)
})
