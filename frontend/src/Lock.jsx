import { useEffect, useState } from 'react'
import { api } from './api.js'

export function Gate({ children }) {
  const [auth, setAuth] = useState(null)
  const [pin, setPin] = useState('')
  const [error, setError] = useState('')

  useEffect(() => { api('/auth').then(setAuth).catch((e) => setError(e.message)) }, [])

  const unlock = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api('/auth/unlock', 'POST', { pin })
      setAuth({ pin_set: true, unlocked: true })
      setPin('')
    } catch (err) {
      setError(err.message)
    }
  }

  if (!auth) return error ? <p className="error" role="alert">{error}</p> : <p role="status">Loading…</p>
  if (auth.unlocked) return children
  return (
    <main>
      <form onSubmit={unlock} style={{ maxWidth: 320, margin: '15vh auto' }}>
        <h1>F.R.I.D.A.Y.</h1>
        <label>PIN <input autoFocus type="password" inputMode="numeric" autoComplete="current-password" pattern="\d{4,12}" required value={pin} onChange={(e) => setPin(e.target.value)} /></label>
        <button type="submit">Unlock</button>
        {error && <p className="error" role="alert">{error}</p>}
      </form>
    </main>
  )
}

export function PinSettings() {
  const [pinSet, setPinSet] = useState(null)
  const [pin, setPin] = useState('')
  const [current, setCurrent] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => { api('/auth').then((a) => setPinSet(a.pin_set)).catch((e) => setError(e.message)) }, [])

  const save = async (value) => {
    setError('')
    setMessage('')
    try {
      const result = await api('/auth/pin', 'PUT', { pin: value, current })
      setPinSet(result.pin_set)
      setPin('')
      setCurrent('')
      setMessage(result.pin_set ? 'PIN saved.' : 'PIN removed.')
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <fieldset>
      <legend>Lock with a PIN</legend>
      <p className="muted">Anyone who can open this portal in a browser on this computer can read your mail summaries and money. A PIN asks for 4 to 12 digits first.</p>
      <div className="toolbar">
        {pinSet && <label>Current PIN <input type="password" inputMode="numeric" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} /></label>}
        <label>{pinSet ? 'New PIN' : 'PIN'} <input type="password" inputMode="numeric" autoComplete="new-password" pattern="\d{4,12}" value={pin} onChange={(e) => setPin(e.target.value)} /></label>
        <button type="button" disabled={!pin} onClick={() => save(pin)}>{pinSet ? 'Change PIN' : 'Set PIN'}</button>
        {pinSet && <button type="button" onClick={() => save('')}>Remove PIN</button>}
        {pinSet && <button type="button" onClick={() => api('/auth/lock', 'POST').then(() => window.location.reload())}>Lock now</button>}
      </div>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
    </fieldset>
  )
}
