import { useState } from 'react'

// Find a sensor by name and open its details.
export default function SensorSearch({ sensors, onPick }) {
  const [query, setQuery] = useState('')
  const wanted = query.trim().toLowerCase()
  const found = wanted ? (sensors ?? []).filter((s) => s.name.toLowerCase().includes(wanted)).slice(0, 6) : []

  function pick(id) {
    setQuery('')
    onPick(id)
  }

  return (
    <form className="search" role="search" onSubmit={(e) => { e.preventDefault(); if (found[0]) pick(found[0].id) }}>
      <input type="search" value={query} placeholder="Search a sensor…" aria-label="Search a sensor"
        onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === 'Escape') setQuery('') }} />
      {wanted && (
        <ul className="search__results">
          {found.map((s) => <li key={s.id}><button type="button" onClick={() => pick(s.id)}>{s.name}</button></li>)}
          {found.length === 0 && <li className="note">No sensor with that name.</li>}
        </ul>
      )}
    </form>
  )
}
