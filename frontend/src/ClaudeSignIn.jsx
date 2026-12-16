import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

// Claude runs through the Claude Code program on this computer, which keeps the login itself.
export default function ClaudeSignIn() {
  const [state, setState] = useState(null)
  const [waiting, setWaiting] = useState(false)
  const [error, setError] = useState('')

  const refresh = useCallback(() => api('/claude-code').then(setState).catch((e) => setError(e.message)), [])
  useEffect(() => { refresh() }, [refresh])
  useEffect(() => {
    if (!waiting) return undefined
    const timer = setInterval(refresh, 3000) // until the browser sign-in finishes
    return () => clearInterval(timer)
  }, [waiting, refresh])
  useEffect(() => { if (state?.signed_in) setWaiting(false) }, [state])

  const run = async (path) => {
    setError('')
    try {
      const next = await api(path, 'POST')
      if (path.endsWith('sign-in')) setWaiting(true)
      else setState(next)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <section className="panel">
      <h2>Claude sign-in</h2>
      <p className="muted">Claude runs through Claude Code on this computer, using your own Claude account. No API key is needed, and this app never sees your login.</p>
      {!state && !error && <p role="status">Checking…</p>}
      {state && !state.installed && <p className="warning">Claude Code is not installed on this computer. Install it from claude.com/claude-code, then come back.</p>}
      {state?.installed && state.signed_in && (
        <p role="status">Signed in{state.email ? ` as ${state.email}` : ''}{state.plan ? ` (${state.plan} plan)` : ''}.</p>
      )}
      {state?.installed && !state.signed_in && (
        <p className="warning">{waiting ? 'Finish signing in in the browser window that opened. This page will update by itself.' : 'Not signed in.'}</p>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      {state?.installed && (
        <p>
          {state.signed_in
            ? <button type="button" onClick={() => window.confirm('Sign out of Claude Code on this computer?') && run('/claude-code/sign-out')}>Sign out</button>
            : <button type="button" className="primary" onClick={() => run('/claude-code/sign-in')}>Sign in with Google or email</button>}
        </p>
      )}
    </section>
  )
}
