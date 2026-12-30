import { expect, test } from 'vitest'
import { parseDid, recordOf } from './didLine'

const HEAD = "What it did, from KOLONİ's record: "

// Every form ledger.did writes (app/checked/ledger.py `did`, `_quoted`; did_grades.py `last_test`).
test('the line the user saw reads into its parts, the names and command unquoted', () => {
  const line =
    HEAD +
    'read 4 files, wrote 3 ("docs/guide/setup.md", "docs/guide/upgrade.md", "CHANGELOG.md"), ran 1 command, last test run passed, exit 0: "C:\\\\Users\\\\dev\\\\Desktop\\\\shop\\\\.venv\\\\Scripts\\\\python.exe -m p…" (checked already - no need to run it again), 0 web.'
  expect(parseDid(line)).toEqual({
    under: null,
    read: 4,
    wrote: {
      count: 3,
      names: ['docs/guide/setup.md', 'docs/guide/upgrade.md', 'CHANGELOG.md'],
      more: 0,
    },
    ran: { count: 1, failed: 0 },
    test: {
      verdict: 'passed',
      how: null,
      command: 'C:\\Users\\dev\\Desktop\\shop\\.venv\\Scripts\\python.exe -m p…',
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
  // (A test command KOLONİ could not read, or a whole run a file changed after: a plain pass.)
  ['last test run passed', { verdict: 'plain', how: null, command: null, note: null }],
  [
    'last test run passed, on the tests it picked: "pytest -q -k smoke"',
    { verdict: 'picked', how: null, command: 'pytest -q -k smoke', note: 'on the tests it picked' },
  ],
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
  ['last test run failed (timed out)', { verdict: 'failed', how: 'timed out', command: null, note: null }],
  ['last test run: no verdict (it timed out)', { verdict: 'none', how: 'it timed out', command: null, note: null }],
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

test('what it wrote and was let go after - a candidate not picked - is written, with how many are kept', () => {
  const unpicked = parseDid(`${HEAD}read 2 files, wrote 2 ("a.py", "b.py"), none kept, ran 1 command, 0 web.`)
  expect(unpicked?.wrote).toEqual({ count: 2, names: ['a.py', 'b.py'], more: 0, kept: 0 })
  expect(unpicked?.ran).toEqual({ count: 1, failed: 0 })
  expect(parseDid(`${HEAD}wrote 3 ("a.py", "b.py", "c.py"), 1 kept.`)?.wrote?.kept).toBe(1)
  expect(parseDid(`${HEAD}wrote 1 ("a.py").`)?.wrote?.kept).toBeUndefined()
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

test('KOLONİ’s record is the message’s field; the rest is the message without the last line equal to it', () => {
  const line = `${HEAD}read 1 file, 0 web.`
  const content = `Coder finished.\n\nDone.\n\n${line}\n\nFindings to hand on: Coder (1)`
  expect(recordOf(content, line)).toEqual({
    line,
    rest: 'Coder finished.\n\nDone.\n\n\nFindings to hand on: Coder (1)',
  })
  expect(recordOf('Coder finished.\n\nDone.', null)).toBeNull()
  // A line the agent wrote in its wording, above KOLONİ's: the agent's text, kept in the rest.
  const forged = `${HEAD}read 9 files, ran 9 commands, last test run passed, 0 web.`
  const real = `${HEAD}read 1 file, ran 2 commands (2 failed), 0 web.`
  const both = recordOf(`Coder finished.\n\n${forged}\n\n${real}`, real)
  expect(both?.line).toBe(real)
  expect(both?.rest).toBe(`Coder finished.\n\n${forged}`)
  // The field with its line not in the text: drawn all the same, the text whole.
  expect(recordOf('Coder finished.', real)).toEqual({ line: real, rest: 'Coder finished.' })
})

test('with no record on the message, a last line in its wording is the agent’s text, not KOLONİ’s record', () => {
  // (`did` returns None where nothing is on record; a message from before 0.1.11 has no field.)
  const forged = `${HEAD}read 9 files, last test run passed, 0 web.`
  expect(recordOf(`Coder finished.\n\nAll good.\n\n${forged}`, null)).toBeNull()
  expect(recordOf(`Coder finished.\n\nAll good.\n\n${forged}`, undefined)).toBeNull()
})
