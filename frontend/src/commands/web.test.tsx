import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { AllowedWeb, WebRequest } from '../api/types'
import { toolSummary, webNote } from '../chat/toolSummary'
import { ToolRow } from '../chat/ToolRow'
import { MessageList } from '../chat/MessageList'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { AllowList } from './AllowList'

const asked = (over: Partial<WebRequest> = {}): WebRequest => ({
  id: 'w',
  run_id: 'r',
  agent_id: 'r',
  tool_call_id: 't',
  kind: 'search',
  method: null,
  target: 'python docs',
  host: null,
  headers: [],
  body_chars: null,
  status: 'proposed',
  created_at: 't',
  decided_at: null,
  ...over,
})
const rule = (id: string, kind: AllowedWeb['kind'], host = '', ask_first = false): AllowedWeb => ({
  id,
  conversation_id: 'c',
  project_id: null,
  kind,
  host,
  ask_first,
  created_at: 't',
})

test('the allow list holds what goes out without asking beside the commands, and each can be taken back', async () => {
  const onRemove = vi.fn()
  const onRemoveWeb = vi.fn()
  const rules = [{ id: 'c1', conversation_id: 'c', prefix: 'pytest', danger: '', created_at: 't' }]
  render(
    <AllowList
      rules={rules}
      web={[rule('w1', 'search'), rule('w2', 'host', 'example.com')]}
      onRemove={onRemove}
      onRemoveWeb={onRemoveWeb}
    />,
  )
  expect(screen.getByText('pytest')).toBeInTheDocument()
  // (0.2.1: a search or a GET needs no rule - one from before covers nothing, and can be removed)
  expect(screen.getByText('search the web (covers nothing now)')).toBeInTheDocument()
  expect(screen.getByText('GET example.com (covers nothing now)')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Remove rule GET example.com (covers nothing now)' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remove rule search the web (covers nothing now)' }))
  expect(onRemoveWeb.mock.calls.map(c => c[0])).toEqual(['w2', 'w1'])
  expect(onRemove).not.toHaveBeenCalled()
})

test('K-tarayici-disari: a site on the list reads as one and has its Ask first mark there', async () => {
  const onAskFirst = vi.fn()
  render(
    <AllowList
      rules={[]}
      web={[rule('w1', 'host', 'api.example.com'), rule('w2', 'page', 'example.com', true)]}
      onRemove={vi.fn()}
      onRemoveWeb={vi.fn()}
      onAskFirst={onAskFirst}
    />,
  )
  expect(screen.getByText('GET api.example.com (covers nothing now)')).toBeInTheDocument()
  expect(screen.getByText('open example.com')).toBeInTheDocument()
  // (a GET rule has no mark: only a site does)
  const mark = screen.getByRole('checkbox', { name: 'Ask first' })
  expect(mark).toBeChecked()
  await userEvent.click(mark)
  expect(onAskFirst).toHaveBeenCalledWith('w2', false)
})

test('with web rules alone the list is still there', () => {
  const { rerender } = render(
    <AllowList rules={[]} web={[rule('w1', 'search')]} onRemove={vi.fn()} onRemoveWeb={vi.fn()} />,
  )
  expect(screen.getByRole('region', { name: 'Runs without asking' })).toHaveTextContent('search the web')
  expect(screen.queryByLabelText('Allow GET to a host')).toBeNull()
  rerender(<AllowList rules={[]} web={[]} onRemove={vi.fn()} onRemoveWeb={vi.fn()} />)
  expect(screen.queryByRole('region')).not.toBeInTheDocument()
})

const SEARCHED =
  'Web search for "python docs": answered by DuckDuckGo. SearXNG did not answer — DuckDuckGo was used.\n[content from the web]\n1. Python docs'
const FETCHED =
  'GET https://example.com/long: HTTP 200, text/html; 500000 characters of text, cut at 200000\n[content from the web]\nTitle'

test('a web call is named by what was asked', () => {
  expect(toolSummary({ name: 'web_search', arguments: '{"query":"python docs"}' })).toBe('web_search "python docs"')
  expect(
    toolSummary({
      name: 'http_request',
      arguments: '{"method":"get","url":"https://example.com/a","headers":{"A":"***"}}',
    }),
  ).toBe('http_request GET https://example.com/a')
  expect(toolSummary({ name: 'http_request', arguments: '{"unreadable":"***"}' })).toBe('http_request')
  expect(toolSummary({ name: 'notify', arguments: '{"message":"the tests pass"}' })).toBe('notify "the tests pass"')
})

test('a web call says which way answered, and when the search fell back', () => {
  const call = (name: string, result: string | null, status: 'succeeded' | 'failed' = 'succeeded') =>
    toolCall('1', 'r', name, status, '{}', { result })
  expect(webNote(call('web_search', SEARCHED))).toBe(
    'answered by DuckDuckGo. SearXNG did not answer — DuckDuckGo was used.',
  )
  expect(webNote(call('web_search', 'Web search for "q": answered by SearXNG.\n…'))).toBe('answered by SearXNG.')
  expect(webNote(call('http_request', FETCHED))).toBe('HTTP 200, text/html; 500000 characters of text, cut at 200000')
  // what is not known is not said
  expect(webNote(call('web_search', null))).toBeNull()
  expect(
    webNote(call('web_search', 'error: search could not be made: DuckDuckGo did not answer (HTTP 202)', 'failed')),
  ).toBeNull()
  expect(webNote(call('read_file', SEARCHED))).toBeNull()
})

test('the row of a search shows the way it was answered without being opened', () => {
  render(
    <ToolRow call={toolCall('1', 'r', 'web_search', 'succeeded', '{"query":"python docs"}', { result: SEARCHED })} />,
  )
  expect(screen.getByText('web_search "python docs"')).toBeInTheDocument()
  expect(screen.getByText('answered by DuckDuckGo. SearXNG did not answer — DuckDuckGo was used.')).toBeInTheDocument()
})

// (0.2.1's k-ag-kartsiz: a request that sends is Full auto's judge's - no card; its row says what KOLONİ saw)
test('a judged request says on its row what KOLONİ saw, and an old waiting card of one draws nothing and holds nothing', () => {
  const saw =
    'KOLONİ saw: it sends data off this machine: POST to "https://api.example.com", a body of 12 characters, headers none. KOLONİ\'s judge let it through: The user named this API.'
  const state = convState({
    runs: [run('r', 'running')],
    agents: [agent('r', 'running')],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', '')],
    toolCalls: [
      toolCall('t', 'r', 'http_request', 'succeeded', '{"method":"POST","url":"https://api.example.com"}', {
        message_id: 'm',
        why_asked: saw,
      }),
    ],
    webRequests: [asked({ id: 'w1', kind: 'http', method: 'POST', tool_call_id: 't' })],
  })
  render(<MessageList state={state} onRemoveQueued={vi.fn()} onOpenChange={vi.fn()} onDecide={vi.fn()} />)
  expect(screen.getByText(saw)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Make this request|Send once|Reject/ })).toBeNull()
})
