import type { Message, Run } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { titleOf } from '../topics/topics'

// Where the topic changes: a line before the first message of a turn whose topic is not
// that of the turn before it. "New" only the first time the topic is seen.
export function topicDividers(state: ConvState, ordered: Message[], runs: Map<string, Run>) {
  const dividers = new Map<string, string>()
  const met = new Set<string>()
  let [turnBefore, topicBefore]: [string | null, string | null | undefined] = [null, undefined]
  for (const message of ordered) {
    if (message.run_id === turnBefore) continue
    turnBefore = message.run_id
    const topic = state.topics.find(t => t.id === runs.get(message.run_id)?.topic_id)
    if (topic && topicBefore !== undefined && topic.id !== topicBefore)
      dividers.set(message.id, `${met.has(topic.id) ? 'Continuing' : 'New topic'}: ${titleOf(state, topic)}`)
    if (topic) met.add(topic.id)
    topicBefore = topic?.id ?? null
  }
  return dividers
}
