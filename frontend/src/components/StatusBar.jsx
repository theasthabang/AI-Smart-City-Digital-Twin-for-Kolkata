import { useEffect, useState } from 'react'
import { useNow } from '../hooks/useNow.js'
import { effectiveStatus } from '../utils/live.js'
import { timeAgo } from '../utils/time.js'
import { Badge, Icon } from './ui'

// Dot color (from the badge tone) + a text label, so the state never relies on color alone.
const STATUS = {
  connecting:   { tone: 'neutral', label: 'Connecting' },
  live:         { tone: 'success', label: 'Live' },
  reconnecting: { tone: 'warning', label: 'Reconnecting' },
  offline:      { tone: 'error',   label: 'Offline' },
}

export default function StatusBar({ status = 'connecting', lastUpdated, lastMessageAt, error, page, account, search, alertCount = 0, onBell }) {
  const now = useNow(1000) // only this small component re-renders every second (on the server's clock)
  // Never "Live" while nothing has arrived for a long time, even if the hook's own timer is late.
  const shown = effectiveStatus(status, lastMessageAt, now)
  const { tone, label } = STATUS[shown] ?? STATUS.connecting

  // The ONLY live region on the page: a screen reader hears "Live", "Reconnecting" or "Offline" when the
  // connection changes. Data updates and "Updated x ago" are never announced.
  const [announcement, setAnnouncement] = useState('')
  useEffect(() => {
    if (shown !== 'connecting') setAnnouncement(`Connection status: ${label}`)
  }, [shown, label])

  return (
    <>
      <header className="topbar">
        <div className="topbar__title">
          <h1><span className="brand-mark"><Icon name="city" size={18} /></span>Kolkata City Twin</h1>
          {page && <span className="topbar__page" aria-hidden="true">{page}</span>}
        </div>
        {search}
        <Badge tone={tone}>{label}</Badge>
        <span className="topbar__clock">
          {new Date(now).toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' })}
        </span>
        <span className="topbar__updated">
          {lastUpdated ? `Updated ${timeAgo(now - lastUpdated.getTime())}` : 'Waiting for first update…'}
        </span>
        {onBell && (
          <button type="button" className="bell" aria-label={`${alertCount} active alerts, show them`} onClick={onBell}>
            <Icon name="bell" size={18} />
            {alertCount > 0 && <span className="bell__count" aria-hidden="true">{alertCount > 99 ? '99+' : alertCount}</span>}
          </button>
        )}
        {account}
        <span className="sr-only" role="status" aria-live="polite" aria-atomic="true">
          {announcement}
        </span>
      </header>
      {error && (
        <div className="banner" role="alert">
          {error} Retrying every 5 seconds.
        </div>
      )}
    </>
  )
}