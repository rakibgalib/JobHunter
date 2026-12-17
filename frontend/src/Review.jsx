import { useEffect, useState } from 'react'
import { api } from './api.js'

export default function Review() {
  const [days, setDays] = useState(7)
  const [text, setText] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api(`/review?days=${days}`).then((r) => setText(r.text)).catch((e) => setError(e.message)) }, [days])
  return (
    <section>
      <h3>Review</h3>
      <label>Period <select value={days} onChange={(e) => setDays(Number(e.target.value))}><option value={1}>Today</option><option value={7}>This week</option><option value={30}>This month</option></select></label>
      {error && <p className="error" role="alert">{error}</p>}
      {text === null && !error && <p>Loading…</p>}
      {text && <pre className="panel" style={{ whiteSpace: 'pre-wrap', padding: 12 }}>{text}</pre>}
    </section>
  )
}
