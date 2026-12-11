import type { AppSettings, AppSettingsPatch } from '../../api/types'
import { fromOf, Legend, Marked, part, Said, useField } from './part'
import { notifySaid } from './said'
import { USUAL } from './usual'

/** Settings › Notifications (This project's before 0.1.11): whether an agent's notifications show on the desktop, in
 *  every project. */
export function useNotifications(settings: AppSettings, desktopAvailable: boolean) {
  const [notifyDesktop, setNotifyDesktop] = useField(settings.notify_desktop)
  const patch: AppSettingsPatch = {
    ...(notifyDesktop !== settings.notify_desktop && { notify_desktop: notifyDesktop }),
  }
  return part(
    patch,
    true,
    <>
      <Said title="Notifications">{notifySaid({ notify_desktop: notifyDesktop }, desktopAvailable)}</Said>
      <Marked from={fromOf(notifyDesktop, settings.notify_desktop, USUAL.notify_desktop)}>
        <Desktop available={desktopAvailable} on={notifyDesktop} set={setNotifyDesktop} />
      </Marked>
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
