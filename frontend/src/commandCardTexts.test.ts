/** The page's words of commands since the command card went (0.2.1, the s3a fix round): what each says is true now -
 *  Full auto's judge decides a command, no card asks, a rule is one from before. */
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
  expect(ROLE_TOOLS.find(tool => tool.name === 'run_command')?.asks).toBeUndefined()
  expect(projectRules).toContain('No card makes a rule any more: these are rules from before, and can only be removed.')
  expect(projectRules).not.toContain('on a card adds one')
  // (0.2.1: no disposable deletes - every delete is the judge's, said nowhere as a switch)
  expect(asked).not.toContain('disposable')
  expect(asked).not.toContain('asks as before')
  expect(outsideApproval).toContain('A command that names one is told to Full auto’s judge as a fact.')
  expect(outsideApproval).not.toContain('by a command that names it')
})
