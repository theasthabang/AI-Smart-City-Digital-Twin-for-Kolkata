import { Badge, Card } from './ui'

const ACCESS = {
  public: 'You can view the map, sensors, charts and alerts.',
  operator: 'You can also acknowledge alerts and run the traffic simulation.',
  admin: 'You can do everything an operator can, and see the Admin page with the audit log.',
}

export default function SettingsPanel({ auth, theme, onTheme }) {
  return (
    <section className="page">
      <h2 className="page__title">Settings</h2>
      <Card>
        <h3 className="page__heading">Profile</h3>
        {auth.email ? (
          <>
            <dl className="facts">
              <div><dt>Email</dt><dd>{auth.email}</dd></div>
              <div><dt>Role</dt><dd><Badge>{auth.role}</Badge></dd></div>
            </dl>
            <p className="note">{ACCESS[auth.role] ?? ACCESS.public}</p>
          </>
        ) : (
          <p className="note">You are not signed in. {ACCESS.public} Use Sign in at the top to see more.</p>
        )}
      </Card>
      <Card>
        <h3 className="page__heading">Appearance</h3>
        <div className="segmented" role="group" aria-label="Theme">
          {['light', 'dark'].map((name) => (
            <button key={name} type="button" aria-pressed={theme === name} onClick={() => onTheme(name)}>
              {name === 'light' ? 'Light' : 'Dark'}
            </button>
          ))}
        </div>
        <p className="note">Saved in this browser only.</p>
      </Card>
    </section>
  )
}
