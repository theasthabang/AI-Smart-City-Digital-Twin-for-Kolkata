import { useEffect, useMemo, useState } from 'react'
import { useSimulation } from '../hooks/useSimulation.js'
import {
  CURRENT_MAIN_GREEN_S, DEFAULTS, MIN_GREEN_S, PRESETS, SATURATION_FLOW, SLIDER_MIN_S,
  barPercent, describeDifference, formatWait, maxMainGreen, ratePerLane,
} from '../utils/simulation.js'
import videoCount from '../data/vehicle_counts.json'
import { Badge, Card } from './ui'

// A number box that only accepts a valid value. While the text is not valid, the last valid value stays in use.
function NumberField({ id, label, unit, value, min, max, step, whole, check, onValid }) {
  const [text, setText] = useState(String(value))
  const [problem, setProblem] = useState(null)
  useEffect(() => setText(String(value)), [value]) // a preset (or a clamp) changed the value from outside

  function change(event) {
    const raw = event.target.value
    setText(raw)
    const n = Number(raw)
    if (raw.trim() === '' || !Number.isFinite(n) || n < min || n > max || (whole && !Number.isInteger(n))) {
      setProblem(`Enter ${whole ? 'a whole number' : 'a number'} from ${min} to ${max}.`)
      return
    }
    const other = check?.(n)
    if (other) {
      setProblem(other)
      return
    }
    setProblem(null)
    onValid(n)
  }

  return (
    <div className="field">
      <label htmlFor={id}>{label}{unit ? ` (${unit})` : ''}</label>
      <input
        id={id} type="number" inputMode="decimal" min={min} max={max} step={step} value={text} onChange={change}
        aria-invalid={problem ? 'true' : undefined} aria-describedby={problem ? `${id}-problem` : undefined}
      />
      {problem && <p className="field__problem" id={`${id}-problem`}>{problem}</p>}
    </div>
  )
}

function PlanCard({ title, plan }) {
  return (
    <Card as="article" className="sim-card">
      <h3 className="sim-card__title">{title}</h3>
      <p className="sim-card__plan">Main green {plan.main_green_s} s, cross green {plan.cross_green_s} s</p>
      <p className="sim-card__label">Average wait, all vehicles (estimate)</p>
      <p className="sim-card__value">{formatWait(plan.weighted_average_wait_s, plan.oversaturated)}</p>
      <dl className="sim-card__roads">
        <div><dt>Main road</dt><dd>{formatWait(plan.main_wait_s, plan.main_oversaturated)} (saturation {plan.main_degree_of_saturation.toFixed(2)})</dd></div>
        <div><dt>Cross road</dt><dd>{formatWait(plan.cross_wait_s, plan.cross_oversaturated)} (saturation {plan.cross_degree_of_saturation.toFixed(2)})</dd></div>
      </dl>
      {plan.oversaturated && <Badge tone="warning">Oversaturated: demand is above capacity</Badge>}
    </Card>
  )
}

function Bar({ tag, tone, seconds, oversaturated }) {
  return (
    <div className="sim-bar">
      <span className="sim-bar__tag">{tag}</span>
      <div className="sim-bar__track" aria-hidden="true">
        <div className={`sim-bar__fill sim-bar__fill--${tone}`} style={{ width: `${barPercent(seconds, oversaturated)}%` }} />
      </div>
      <span className="sim-bar__value">{formatWait(seconds, oversaturated)}</span>
    </div>
  )
}

const VIDEO_RATE = ratePerLane(videoCount)

// What if the main road got more or less green? An ESTIMATE from a simplified model. The arrival rates are ASSUMED,
// except that the main road's can be filled from a count of a demo video (ml/vehicle_counting.ipynb).
export default function SimulationPanel() {
  const [cycle, setCycle] = useState(DEFAULTS.cycle)
  const [lost, setLost] = useState(DEFAULTS.lost)
  const [mainRate, setMainRate] = useState(DEFAULTS.mainRate)
  const [crossRate, setCrossRate] = useState(DEFAULTS.crossRate)
  const [chosen, setChosen] = useState(CURRENT_MAIN_GREEN_S)

  const maxMain = maxMainGreen(cycle, lost)
  const mainGreen = Math.min(chosen, maxMain)                                        // the cross road keeps at least 10 s
  const currentMain = Math.min(CURRENT_MAIN_GREEN_S, cycle - lost - MIN_GREEN_S)
  const crossGreen = cycle - lost - mainGreen

  const inputs = useMemo(() => ({
    main_green_s: mainGreen, current_main_green_s: currentMain, cycle_s: cycle, lost_s: lost,
    main_rate: mainRate, cross_rate: crossRate, saturation_flow: SATURATION_FLOW,
  }), [mainGreen, currentMain, cycle, lost, mainRate, crossRate])
  const { result, loading, error } = useSimulation(inputs)

  const suggested = result ? Math.min(Math.max(result.recommended_main_green_s, SLIDER_MIN_S), maxMain) : null
  const suggestionOutOfRange = result && suggested !== result.recommended_main_green_s

  const rows = result && [
    { label: 'Main road', cur: result.current.main_wait_s, curOver: result.current.main_oversaturated, next: result.new.main_wait_s, nextOver: result.new.main_oversaturated },
    { label: 'Cross road', cur: result.current.cross_wait_s, curOver: result.current.cross_oversaturated, next: result.new.cross_wait_s, nextOver: result.new.cross_oversaturated },
    { label: 'Weighted average', cur: result.current.weighted_average_wait_s, curOver: result.current.oversaturated, next: result.new.weighted_average_wait_s, nextOver: result.new.oversaturated },
  ]

  return (
    <section className="sim" aria-labelledby="sim-title">
      <header className="sim__head">
        <h2 id="sim-title">Signal timing what-if</h2>
        <Badge>Estimate</Badge>
      </header>
      <p className="sim__intro">
        One junction, two roads sharing one signal cycle. Everything here is an <strong>estimate</strong> from a simplified textbook model
        (Webster, 1958). The arrival rates are <strong>assumptions</strong>, unless you use the count from the demo video below. There is no live counting.
      </p>

      <div className="sim__controls">
        <label htmlFor="main-green" className="sim__slider-label">Main road green time</label>
        <div className="sim__slider-row">
          <input
            id="main-green" type="range" min={SLIDER_MIN_S} max={maxMain} step={1} value={mainGreen}
            aria-valuetext={`${mainGreen} seconds`} onChange={(e) => setChosen(Number(e.target.value))}
          />
          <output htmlFor="main-green" className="sim__slider-value">{mainGreen} s</output>
        </div>
        <p className="note">Cross road green: {crossGreen} s (cycle {cycle} s, minus {lost} s lost time, minus the main green). Current plan: main green {currentMain} s.</p>
      </div>

      <div className="sim__video">
        <p>
          <strong>Demo video count:</strong> {videoCount.vehicles} vehicles in {videoCount.duration_s} s across {videoCount.lanes} lanes,
          about {VIDEO_RATE.toFixed(2)} per second per lane.
          <button type="button" className="sim-preset" aria-pressed={mainRate === VIDEO_RATE} onClick={() => setMainRate(VIDEO_RATE)}>
            Fill from video count
          </button>
        </p>
        <p className="note">
          Counted with YOLOv8 from a <a href={videoCount.video_source} target="_blank" rel="noreferrer">stock video</a> ({videoCount.video_licence}).
          It is not Kolkata traffic. It fills the main road only.
          {videoCount.error_percent == null ? ' Not yet checked against a hand count.' : ` Difference from a hand count: ${videoCount.error_percent}%.`}
        </p>
      </div>

      {loading && !result && <p className="note" aria-busy="true">Calculating the estimate…</p>}
      {error && <p className="note note--error">Couldn't calculate the estimate. {error}</p>}

      {result && (
        <>
          <div className="sim__cards">
            <PlanCard title="Current plan" plan={result.current} />
            <PlanCard title="With your change" plan={result.new} />
            <Card as="article" className="sim-card">
              <h3 className="sim-card__title">Difference</h3>
              <p className="sim-card__label">Average wait, all vehicles (estimate)</p>
              <p className="sim-card__value">{describeDifference(result.difference.weighted_average_wait_s)}</p>
              <dl className="sim-card__roads">
                <div><dt>Main road</dt><dd>{describeDifference(result.difference.main_wait_s)}</dd></div>
                <div><dt>Cross road</dt><dd>{describeDifference(result.difference.cross_wait_s)}</dd></div>
              </dl>
              {(result.current.oversaturated || result.new.oversaturated) && (
                <p className="note">A road is oversaturated in one of the plans, so its real wait is longer than shown. Treat this difference with extra care.</p>
              )}
            </Card>
          </div>

          <section aria-labelledby="sim-bars-title" className="sim-bars">
            <h3 id="sim-bars-title" className="sim__section">Estimated average wait (bars stop at {120} s)</h3>
            {rows.map((row) => (
              <div className="sim-bar-row" key={row.label}>
                <h4 className="sim-bar-row__label">{row.label}</h4>
                <Bar tag="Current" tone="current" seconds={row.cur} oversaturated={row.curOver} />
                <Bar tag="With your change" tone="new" seconds={row.next} oversaturated={row.nextOver} />
              </div>
            ))}
          </section>

          <p className="sim-suggest">
            <strong>Suggested main green: {result.recommended_main_green_s} s (estimate)</strong>
            {suggested === mainGreen ? (
              <span> Your slider is already there.</span>
            ) : (
              <button type="button" className="sim-suggest__button" onClick={() => setChosen(suggested)}>
                Use {suggested} s
              </button>
            )}
            {suggestionOutOfRange && <span className="note"> The slider only goes to {suggested} s.</span>}
            {result.recommended_oversaturated && <span className="note"> Even this plan has an oversaturated road: more green time cannot fix too many vehicles.</span>}
          </p>
        </>
      )}

      <details className="sim-advanced">
        <summary>Advanced</summary>
        <p className="note">The presets set only the two arrival rates. They are assumptions for trying things out, not counts.</p>
        <div className="sim-presets" role="group" aria-label="Arrival rate presets (assumptions)">
          {PRESETS.map((preset) => (
            <button
              key={preset.id} type="button" className="sim-preset"
              aria-pressed={mainRate === preset.mainRate && crossRate === preset.crossRate}
              onClick={() => { setMainRate(preset.mainRate); setCrossRate(preset.crossRate) }}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <div className="sim-fields">
          <NumberField id="main-rate" label={mainRate === VIDEO_RATE ? 'Main road arrivals (from video)' : 'Main road arrivals (assumed)'} unit="vehicles per second" value={mainRate} min={0.01} max={1} step={0.01} onValid={setMainRate} />
          <NumberField id="cross-rate" label="Cross road arrivals (assumed)" unit="vehicles per second" value={crossRate} min={0.01} max={1} step={0.01} onValid={setCrossRate} />
          <NumberField
            id="cycle" label="Cycle length" unit="seconds" value={cycle} min={40} max={180} step={1} whole onValid={setCycle}
            check={(n) => (n - lost < SLIDER_MIN_S + MIN_GREEN_S ? `Cycle minus lost time must be at least ${SLIDER_MIN_S + MIN_GREEN_S} s, so the slider has room.` : null)}
          />
          <NumberField
            id="lost" label="Lost time per cycle" unit="seconds" value={lost} min={0} max={30} step={1} whole onValid={setLost}
            check={(n) => (cycle - n < SLIDER_MIN_S + MIN_GREEN_S ? `Cycle minus lost time must be at least ${SLIDER_MIN_S + MIN_GREEN_S} s, so the slider has room.` : null)}
          />
        </div>
      </details>

      {result && (
        <section aria-labelledby="sim-assumptions-title">
          <h3 id="sim-assumptions-title" className="sim__section">Assumptions</h3>
          <ul className="sim__assumptions">
            {result.assumptions.map((text) => <li key={text}>{text}</li>)}
          </ul>
        </section>
      )}
    </section>
  )
}