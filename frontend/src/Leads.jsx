import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

const STAGES = ['lead', 'proposal', 'won', 'paid', 'lost']
const EMPTY = { client: '', title: '', platform: '', stage: 'lead', value: '', currency: 'USD', follow_up: '' }

export default function Leads() {
  const [leads, setLeads] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const load = useCallback(() => api('/leads').then(setLeads).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])
  const set = (patch) => setForm({ ...form, ...patch })

  const run = async (action, done) => {
    setError('')
    try {
      await action()
      setMessage(done)
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  const add = (e) => {
    e.preventDefault()
    run(() => api('/leads', 'POST', { ...form, value: form.value === '' ? null : Number(form.value) }).then(() => setForm(EMPTY)), 'Lead added.')
  }

  return (
    <section>
      <h3>My freelance leads</h3>
      <form onSubmit={add} className="toolbar">
        <label>Client <input required maxLength={120} value={form.client} onChange={(e) => set({ client: e.target.value })} /></label>
        <label>Project <input maxLength={200} value={form.title} onChange={(e) => set({ title: e.target.value })} /></label>
        <label>Where from <input maxLength={60} value={form.platform} placeholder="Upwork" onChange={(e) => set({ platform: e.target.value })} /></label>
        <label>Stage <select value={form.stage} onChange={(e) => set({ stage: e.target.value })}>{STAGES.map((s) => <option key={s}>{s}</option>)}</select></label>
        <label>Value <input type="number" min="0" step="0.01" value={form.value} onChange={(e) => set({ value: e.target.value })} /></label>
        <label>Follow up on <input type="date" value={form.follow_up} onChange={(e) => set({ follow_up: e.target.value })} /></label>
        <button type="submit">Add lead</button>
      </form>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!leads && !error && <p>Loading…</p>}
      {leads?.length === 0 && <p>No leads yet. Add the clients and projects you are chasing, and Friday will remind you when to follow up.</p>}
      <ul className="cards">
        {leads?.map((l) => (
          <li key={l.id}>
            <div className="row">
              <div>
                <strong>{l.client}</strong> {l.title}
                <p className="muted">
                  {[l.platform, l.value != null && `${l.value.toLocaleString()} ${l.currency}`, l.follow_up && `follow up ${l.follow_up}`].filter(Boolean).join(' · ')}
                  {l.follow_up_due ? ' · time to follow up' : ''}
                </p>
              </div>
              <div className="actions">
                <label>
                  <span className="sr-only">Stage of {l.client}</span>
                  <select value={l.stage} onChange={(e) => run(() => api(`/leads/${l.id}`, 'PATCH', { stage: e.target.value }), `${l.client} is now ${e.target.value}.`)}>
                    {STAGES.map((s) => <option key={s}>{s}</option>)}
                  </select>
                </label>
                <button type="button" onClick={() => run(() => api(`/leads/${l.id}`, 'DELETE'), `Removed ${l.client}.`)}>
                  Remove<span className="sr-only"> {l.client}</span>
                </button>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
