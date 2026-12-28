import { useState } from 'react'
import { onPhone, useOnPhone } from '../shell/phone'
import { useApp } from '../state/store'

const OPEN_KEY = 'koloni-chat-open'

function storedOpen(): boolean {
  try {
    return localStorage.getItem(OPEN_KEY) !== '0'
  } catch {
    return true
  }
}

/** Kept in this browser for the next time. */
export function keepChatOpen(open: boolean) {
  try {
    localStorage.setItem(OPEN_KEY, open ? '1' : '0')
  } catch {
    // the preference just does not persist
  }
}

export function setChatOpen(open: boolean) {
  if (onPhone()) return // (nothing under it to show)
  useApp.setState({ chatOpen: open })
  keepChatOpen(open)
}

/** Whether the chat is open: as said since the page was loaded, else as this browser kept it; on a phone always. */
export function useChatIsOpen(): boolean {
  const [kept] = useState(storedOpen)
  const said = useApp(s => s.chatOpen)
  const phone = useOnPhone()
  return phone || (said ?? kept)
}
