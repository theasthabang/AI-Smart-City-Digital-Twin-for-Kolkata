import { useState } from 'react'
import { useLiveSensors } from './hooks/useLiveSensors.js'
import { useNow } from './hooks/useNow.js'
import StatusBar from './components/StatusBar.jsx'
import SummaryCards from './components/SummaryCards.jsx'
import MapView from './components/MapView.jsx'
import Legend from './components/Legend.jsx'
import SensorPanel from './components/SensorPanel.jsx'

export default function App() {
  // One live data source for the whole app: HTTP first, then the websocket (polling while it is down).
  const { sensors, status, lastUpdated, lastMessageAt, loading, error } = useLiveSensors()
  const now = useNow(5000) // drives the stale check; re-evaluated every 5 s
  const [selectedId, setSelectedId] = useState(null)
  const selected = sensors?.find((s) => s.id === selectedId) ?? null

  return (
    <div className="app">
      <StatusBar status={status} lastUpdated={lastUpdated} lastMessageAt={lastMessageAt} error={error} />
      <div className="workspace">
        <div className="main-col">
          <SummaryCards sensors={sensors} now={now} loading={loading} />
          <div className="map-wrap">
            <MapView
              sensors={sensors}
              loading={loading}
              error={error}
              now={now}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
            <Legend />
          </div>
        </div>
        <SensorPanel sensor={selected} now={now} onClose={() => setSelectedId(null)} />
      </div>
    </div>
  )
}