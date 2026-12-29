import { useCallback, useEffect, useRef, useState } from 'react'
import { useAuth } from './hooks/useAuth.js'
import { useAlerts } from './hooks/useAlerts.js'
import { useLiveSensors } from './hooks/useLiveSensors.js'
import { useNow } from './hooks/useNow.js'
import AccountMenu from './components/AccountMenu.jsx'
import StatusBar from './components/StatusBar.jsx'
import SummaryCards from './components/SummaryCards.jsx'
import MapView from './components/MapView.jsx'
import Legend from './components/Legend.jsx'
import SensorPanel from './components/SensorPanel.jsx'
import SensorList from './components/SensorList.jsx'
import AlertList from './components/AlertList.jsx'
import AppTabs from './components/AppTabs.jsx'
import SimulationPanel from './components/SimulationPanel.jsx'
import AdminPanel from './components/AdminPanel.jsx'

export default function App() {
  const auth = useAuth()
  // One live data source for the whole app: HTTP first, then the websocket (polling while it is down).
  const { sensors, status, lastUpdated, lastMessageAt, loading, error } = useLiveSensors()
  const now = useNow(5000) // the server's clock; drives the stale check, re-evaluated every 5 s
  const alertState = useAlerts() // open alerts, refreshed every 30 s
  const activeAlerts = alertState.alerts ? alertState.alerts.filter((a) => a.status === 'active').length : null
  const [selectedId, setSelectedId] = useState(null)
  const selected = sensors?.find((s) => s.id === selectedId) ?? null
  const sideRef = useRef(null)
  const [chosenTab, setTab] = useState('dashboard')
  const tab = chosenTab === 'admin' && !auth.isAdmin ? 'dashboard' : chosenTab // signing out leaves the admin page
  const [simulationOpened, setSimulationOpened] = useState(false) // the simulation panel is only built (and asks the API) once it was opened
  const selectTab = useCallback((id) => {
    setTab(id)
    if (id === 'simulation') setSimulationOpened(true)
  }, [])

  // Closing the panel hands the focus back to the sensor's button in the list, so a keyboard user does not lose their place.
  const closePanel = useCallback(() => {
    if (selectedId != null) sideRef.current?.querySelector(`[data-sensor-id="${selectedId}"]`)?.focus()
    setSelectedId(null)
  }, [selectedId])

  // A list button is a toggle (aria-pressed): pressing the selected sensor again clears the selection.
  const toggleFromList = useCallback((id) => setSelectedId((current) => (current === id ? null : id)), [])

  useEffect(() => {
    if (selectedId == null) return
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !event.defaultPrevented) closePanel()
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [selectedId, closePanel])

  return (
    <div className="app">
      {tab === 'dashboard' && (
        <a
          className="skip-link"
          href="#sensor-list"
          onClick={(event) => {
            event.preventDefault()
            document.getElementById('sensor-list')?.focus()
          }}
        >
          Skip to sensor list
        </a>
      )}
      <StatusBar
        status={status}
        lastUpdated={lastUpdated}
        lastMessageAt={lastMessageAt}
        error={error}
        tabs={<AppTabs active={tab} onChange={selectTab} showAdmin={auth.isAdmin} />}
        account={<AccountMenu auth={auth} />}
      />
      <div role="tabpanel" id="panel-dashboard" aria-labelledby="tab-dashboard" className="tabpanel" hidden={tab !== 'dashboard'}>
        <div className="workspace">
          <div className="main-col">
            <SummaryCards sensors={sensors} now={now} loading={loading} alertCount={activeAlerts} />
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
          <div className="side" ref={sideRef}>
            <SensorPanel sensor={selected} now={now} onClose={closePanel} />
            <AlertList
              alerts={alertState.alerts}
              error={alertState.error}
              now={now}
              selectedSensorId={selectedId}
              onSelectSensor={setSelectedId}
              onAcknowledge={alertState.acknowledge}
              pendingIds={alertState.pendingIds}
              ackError={alertState.ackError}
              canAcknowledge={auth.isStaff}
            />
            <SensorList sensors={sensors} now={now} selectedId={selectedId} onSelect={toggleFromList} />
          </div>
        </div>
      </div>
      <div role="tabpanel" id="panel-simulation" aria-labelledby="tab-simulation" className="tabpanel" hidden={tab !== 'simulation'}>
        {simulationOpened && (auth.isStaff ? <SimulationPanel /> : (
          <section className="sim">
            <h2>Signal timing what-if</h2>
            <p>Sign in as operator or admin to run the simulation.</p>
          </section>
        ))}
      </div>
      {auth.isAdmin && (
        <div role="tabpanel" id="panel-admin" aria-labelledby="tab-admin" className="tabpanel" hidden={tab !== 'admin'}>
          {tab === 'admin' && <AdminPanel />}
        </div>
      )}
    </div>
  )
}