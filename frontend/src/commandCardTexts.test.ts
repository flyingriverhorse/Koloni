/** The page's words of commands since the command card went (0.2.1, the s3a fix round): what each says is true now -
 *  Full auto's judge decides a command, no card asks, no "Always run" rule is left. */
import { expect, test } from 'vitest'
import { ROLE_TOOLS } from './agents/roleTools'
import { LEVELS } from './chat/levels'
import outsideApproval from './commands/OutsideApproval.tsx?raw'
import projectRules from './commands/ProjectRules.tsx?raw'
import asked from './shell/sections/Asked.tsx?raw'

test('no page text says a command asks on a card', () => {
  expect(LEVELS.full_auto.says).toBe(
    'Changes and commands run; a command the judge finds risky is not run - ask again in your own words to have it run',
  )
  // (0.2.1's k-ag-kartsiz: no tile asks at all - the field is gone)
  expect(ROLE_TOOLS.every(tool => !('asks' in tool))).toBe(true)
  expect(projectRules).not.toContain('allowed-commands')
  expect(asked).not.toContain('“Always run” commands')
  // (0.2.1: no disposable deletes - every delete is the judge's, said nowhere as a switch)
  expect(asked).not.toContain('disposable')
  expect(asked).not.toContain('asks as before')
  expect(outsideApproval).toContain('a command that names one is told to it as a fact.')
  expect(outsideApproval).not.toContain('by a command that names it')
})
