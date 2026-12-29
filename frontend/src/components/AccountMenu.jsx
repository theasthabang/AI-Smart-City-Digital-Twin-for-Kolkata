import { useState } from 'react'
import { Badge, Icon } from './ui'

export default function AccountMenu({ auth }) {
  const [open, setOpen] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)

  if (auth.email) {
    return (
      <div className="account">
        <Badge>{auth.role}</Badge>
        <span className="account__email">{auth.email}</span>
        <button type="button" className="account__button" onClick={auth.signOut}><Icon name="logout" />Sign out</button>
      </div>
    )
  }

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    const error = await auth.signIn(email, password)
    setBusy(false)
    setProblem(error)
    if (!error) {
      setPassword('')
      setOpen(false)
    }
  }

  return (
    <div className="account">
      <button type="button" className="account__button" aria-expanded={open} onClick={() => setOpen(!open)}><Icon name="user" />Sign in</button>
      {open && (
        <form className="account__form" onSubmit={submit} aria-label="Sign in">
          <label>Email<input type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label>Password<input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          {problem && <p className="note note--error" role="alert">{problem}</p>}
          <button type="submit" className="account__button" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
      )}
    </div>
  )
}
