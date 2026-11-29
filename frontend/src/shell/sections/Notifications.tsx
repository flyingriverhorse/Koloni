import type { AppSettings, AppSettingsPatch } from '../../api/types'
import { GUIDE } from '../guide'
import { fromOf, Legend, Marked, part, Row, Said, useField } from './part'
import { notifySaid } from './said'
import { USUAL } from './usual'

/** Settings › Notifications (This project's before 0.1.11): whether an agent's notifications show on the desktop, in
 *  every project, and the time of each project's day summary. */
export function useNotifications(settings: AppSettings, desktopAvailable: boolean) {
  const [notifyDesktop, setNotifyDesktop] = useField(settings.notify_desktop)
  const [dayNote, setDayNote] = useField(settings.day_note_at ?? '')
  const patch: AppSettingsPatch = {
    ...(notifyDesktop !== settings.notify_desktop && { notify_desktop: notifyDesktop }),
    ...((dayNote || null) !== settings.day_note_at && { day_note_at: dayNote || null }),
  }
  return part(
    patch,
    true,
    <>
      <Said title="Notifications">
        {notifySaid({ notify_desktop: notifyDesktop, day_note_at: dayNote || null }, desktopAvailable)}
      </Said>
      <Marked from={fromOf(notifyDesktop, settings.notify_desktop, USUAL.notify_desktop)}>
        <Desktop available={desktopAvailable} on={notifyDesktop} set={setNotifyDesktop} />
      </Marked>
      <Row
        label="Send the day’s summary at"
        htmlFor="day-note-at"
        doc={GUIDE.settingsNotifications}
        from={fromOf(dayNote, settings.day_note_at ?? '', '')}
        why="Once a day, by this computer’s clock: each project’s Usage Today numbers as text, one desktop notification for each project that had a message that day. Counted from the record; no model is asked. Empty: not sent."
      >
        <input
          id="day-note-at"
          type="time"
          className="input mono"
          value={dayNote}
          onChange={e => setDayNote(e.target.value)}
        />
      </Row>
      <Legend />
    </>,
  )
}

/** A desktop notification, where this system shows one. */
function Desktop({ available, on, set }: { available: boolean; on: boolean; set: (on: boolean) => void }) {
  return (
    <>
      {/* One that is already on can still be taken off. */}
      <label className={`choice${available || on ? '' : ' choice-disabled'}`}>
        <input type="checkbox" checked={on} disabled={!available && !on} onChange={e => set(e.target.checked)} />
        <span>
          Show a desktop notification
          <span className="choice-note">
            {available
              ? 'On this machine, as “KOLONİ” (with the project’s name where the chat has a folder): when an agent notifies you, and when something waits for you - in every chat. Off, agents have no notify tool.'
              : 'A desktop notification is not available on this system.'}
          </span>
        </span>
      </label>
    </>
  )
}
