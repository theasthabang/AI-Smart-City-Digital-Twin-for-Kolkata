import { useCallback, useEffect, useRef, useState } from 'react'
import { useAuth } from './hooks/useAuth.js'
import { useAlerts } from './hooks/useAlerts.js'
import { useLiveSensors } from './hooks/useLiveSensors.js'
import { useNow } from './hooks/useNow.js'
import AccountMenu from './components/AccountMenu.jsx'
import StatusBar from './components/StatusBar.jsx'
import SummaryCards from './components/SummaryCards.jsx'
import Insights from './components/Insights.jsx'
import CityTrend from './components/CityTrend.jsx'
import SensorSearch from './components/SensorSearch.jsx'
import { ForecastAccuracy, SystemStatus, WhatIfCard } from './components/CityCards.jsx'
import { useCityTrend } from './hooks/useCityTrend.js'
import MapView from './components/MapView.jsx'
import Legend from './components/Legend.jsx'
import SensorPanel from './components/SensorPanel.jsx'
import SensorList from './components/SensorList.jsx'
import AlertList from './components/AlertList.jsx'
import Sidebar from './components/Sidebar.jsx'
import SettingsPanel from './components/SettingsPanel.jsx'
import { useUiPrefs } from './hooks/useUiPrefs.js'
import SimulationPanel from './components/SimulationPanel.jsx'
import AdminPanel from './components/AdminPanel.jsx'

const PAGES = { dashboard: 'Kolkata Digital Twin', simulation: 'Traffic simulation', admin: 'Administration', settings: 'Settings' }
const focusOnOpen = (box) => box?.focus() // moves the keyboard into the popup when it opens
export default function App() {
  const auth = useAuth()
  const { theme, setTheme, collapsed, toggleMenu } = useUiPrefs()
  // One live data source for the whole app: HTTP first, then the websocket (polling while it is down).
  const { sensors, status, lastUpdated, lastMessageAt, loading, error } = useLiveSensors()
  const now = useNow(5000) // the server's clock; drives the stale check, re-evaluated every 5 s
  const alertState = useAlerts() // open alerts, refreshed every 30 s
  const activeAlerts = alertState.alerts ? alertState.alerts.filter((a) => a.status === 'active').length : null
  const [selectedId, setSelectedId] = useState(null)
  const selected = sensors?.find((s) => s.id === selectedId) ?? null
  const sideRef = useRef(null)
  const trend = useCityTrend()
  const [layer, setLayer] = useState('all') // which sensors the map shows
  const shown = sensors && layer !== 'all' ? sensors.filter((s) => (s.type === 'air_quality_real') === (layer === 'real')) : sensors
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

  const openSensor = useCallback((id) => {
    selectTab('dashboard')
    setSelectedId(id)
  }, [selectTab])
  const showAlerts = useCallback(() => {
    selectTab('dashboard')
    setTimeout(() => document.querySelector('.alert-list')?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' }), 0)
  }, [selectTab])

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
    <div className={collapsed ? 'app app--collapsed' : 'app'}>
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
      <Sidebar active={tab} onChange={selectTab} showAdmin={auth.isAdmin} collapsed={collapsed} onToggle={toggleMenu} />
      <div className="shell">
      <StatusBar
        status={status}
        lastUpdated={lastUpdated}
        lastMessageAt={lastMessageAt}
        error={error}
        page={PAGES[tab]}
        search={<SensorSearch sensors={sensors} onPick={openSensor} />}
        alertCount={activeAlerts ?? 0}
        onBell={showAlerts}
        account={<AccountMenu auth={auth} />}
      />
      <div role="tabpanel" id="panel-dashboard" aria-labelledby="tab-dashboard" className="tabpanel" hidden={tab !== 'dashboard'}>
        <div className="workspace">
          <div className="main-col">
            <SummaryCards sensors={sensors} now={now} loading={loading} alertCount={activeAlerts} trend={trend} />
            <div className="map-wrap">
              <MapView
                sensors={shown}
                loading={loading}
                error={error}
                now={now}
                selectedId={selectedId}
                onSelect={setSelectedId}
              />
              <Legend />
              <label className="layer">
                <span className="sr-only">Sensors on the map</span>
                <select value={layer} onChange={(e) => setLayer(e.target.value)}>
                  <option value="all">All sensors</option>
                  <option value="sim">Simulated only</option>
                  <option value="real">Real stations only</option>
                </select>
              </label>
            </div>
            <Insights sensors={sensors} alerts={alertState.alerts} now={now} onSelect={setSelectedId}>
                            <ForecastAccuracy />
              <SystemStatus status={status} sensors={sensors} now={now} />
              <WhatIfCard onOpen={() => selectTab('simulation')} />
            </Insights>
          </div>
          <div className="side" ref={sideRef}>
                        {selected && tab === 'dashboard' && (
              <div className="modal" onClick={(e) => e.target === e.currentTarget && closePanel()}>
                <div className="modal__box" role="dialog" aria-modal="true" aria-label={selected.name} tabIndex={-1} ref={focusOnOpen}>
                  <SensorPanel sensor={selected} now={now} onClose={closePanel} />
                </div>
              </div>
            )}
            <CityTrend points={trend} />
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
      {tab === 'settings' && <SettingsPanel auth={auth} theme={theme} onTheme={setTheme} />}
      </div>
    </div>
  )
}