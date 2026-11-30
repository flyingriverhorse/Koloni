import { type ComponentProps, useState } from 'react'
import type { Project } from '../api/types'
import { ChatRuns } from '../chat/ChatRuns'
import { useApp } from '../state/store'
import { isPagePlace, type PagePlace, ProjectPage } from './ProjectPage'

/** The window asked for: at which place of the page, a new count each time, and whose - a project's id, or a plain
 *  chat's (`chat:<id>`), or null where no chat is open. */
export interface PageAsk {
  place: PagePlace
  n: number
  of: string | null
}

/**
 * Where the Project page's window is asked for (0.1.11): ⚙ beside the folder button, the Chats page, Ctrl+K and the
 * links that name a place of it all ask through the store's `askSettings`, as Settings' places are asked; `take` keeps
 * those of the page and leaves the rest to Settings. A place of Settings asked from the window (a link in it) hides
 * the window, kept as Settings keeps its sections, so what is typed in it stays until it is shown again or closed. Its
 * project gone - a chat of another folder opened (Ctrl+K, Back), or it was deleted - or, for a plain chat, another chat
 * opened: the window goes, what was not saved in it with it, and does not open again when that one is back.
 */
export function usePageAsk(projectId: string | null) {
  const chat = useApp(s => s.conv?.conversation.id ?? null)
  const of = projectId ?? (chat && `chat:${chat}`)
  const [asked, setAsked] = useState<PageAsk | null>(null)
  const [shown, setShown] = useState(false)
  if (asked && asked.of !== of) setAsked(null)
  return {
    asked: asked?.of === of ? asked : null,
    shown,
    /** A place asked for: true where Settings is to open on it, false where it is the Project page's (its window
     *  opens) or nothing was asked. */
    opensSettings: (place: { section: string; n: number } | null) => {
      if (!place) return false
      const page = isPagePlace(place.section)
      setShown(page)
      if (isPagePlace(place.section)) setAsked({ place: place.section, n: place.n, of })
      return !page
    },
    close: () => setAsked(null),
  }
}

type Props = Omit<ComponentProps<typeof ProjectPage>, 'project' | 'asked' | 'onClose'> & {
  /** The open chat's folder; none for a plain chat: then its own runs without asking. */
  project: Project | null
  asked: PageAsk | null
  /** False while Settings is shown in its place (kept, hidden). */
  shown: boolean
  onClose: () => void
}

/** The window over the chat: the open chat's Project page, or, for a chat with no folder, what runs without asking in it. */
export function ProjectWindow({ project, asked, shown, onClose, ...page }: Props) {
  if (!asked) return null
  if (!project) return <ChatRuns hidden={!shown} onClose={onClose} />
  return <ProjectPage key={project.id} project={project} asked={asked} hidden={!shown} onClose={onClose} {...page} />
}
