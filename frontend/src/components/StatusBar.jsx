import { useNow } from '../hooks/useNow.js'
import { effectiveStatus } from '../utils/live.js'
import { timeAgo } from '../utils/time.js'
import { Badge } from './ui'

// Dot color (from the badge tone) + a text label, so the state never relies on color alone.
const STATUS = {
  connecting:   { tone: 'neutral', label: 'Connecting' },
  live:         { tone: 'success', label: 'Live' },
  reconnecting: { tone: 'warning', label: 'Reconnecting' },
  offline:      { tone: 'error',   label: 'Offline' },
}

export default function StatusBar({ status = 'connecting', lastUpdated, lastMessageAt, error }) {
  const now = useNow(1000) // only this small component re-renders every second
  // Never "Live" while nothing has arrived for a long time, even if the hook's own timer is late.
  const shown = effectiveStatus(status, lastMessageAt, now)
  const { tone, label } = STATUS[shown] ?? STATUS.connecting

  return (
    <>
      <header className="topbar">
        <h1>Kolkata City Twin</h1>
        <Badge tone={tone}>{label}</Badge>
        <span className="topbar__updated">
          {lastUpdated ? `Updated ${timeAgo(now - lastUpdated.getTime())}` : 'Waiting for first update…'}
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