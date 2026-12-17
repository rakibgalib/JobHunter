import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

const EMPTY = { kind: 'income', amount: '', currency: 'USD', who: '', note: '', day: '' }

export default function Money() {
  const [data, setData] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [invoice, setInvoice] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => api('/money').then(setData).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])
  const set = (patch) => setForm({ ...form, ...patch })

  const add = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api('/money', 'POST', { ...form, amount: Number(form.amount) })
      setForm(EMPTY)
      setMessage('Saved.')
      await load()
    } catch (err) {
      setError(err.message)
    }
  }

  const makeInvoice = async (entry) => {
    setError('')
    try {
      setInvoice((await api(`/invoice?client=${encodeURIComponent(entry.who)}&currency=${entry.currency}`)).text)
    } catch (err) {
      setError(err.message)
    }
  }

  const totals = Object.entries(data?.summary.by_currency ?? {})

  return (
    <section>
      <h3>{data ? `This month (${data.summary.month})` : 'This month'}</h3>
      {data && totals.length === 0 && <p>Nothing logged this month.</p>}
      <ul className="cards">
        {totals.map(([currency, t]) => (
          <li key={currency}><strong>{currency}</strong> · in {t.income.toLocaleString()} · out {t.expense.toLocaleString()} · net {t.net.toLocaleString()}</li>
        ))}
      </ul>
      <form onSubmit={add} className="toolbar">
        <label>Type <select value={form.kind} onChange={(e) => set({ kind: e.target.value })}><option value="income">Money in</option><option value="expense">Money out</option></select></label>
        <label>Amount <input required type="number" min="0.01" step="0.01" value={form.amount} onChange={(e) => set({ amount: e.target.value })} /></label>
        <label>Currency <input required minLength={3} maxLength={3} size={4} value={form.currency} onChange={(e) => set({ currency: e.target.value.toUpperCase() })} /></label>
        <label>Client or shop <input maxLength={120} value={form.who} onChange={(e) => set({ who: e.target.value })} /></label>
        <label>Note <input maxLength={300} value={form.note} onChange={(e) => set({ note: e.target.value })} /></label>
        <label>Date <input type="date" value={form.day} onChange={(e) => set({ day: e.target.value })} /></label>
        <button type="submit">Add</button>
      </form>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p>Loading…</p>}
      {data?.entries.length === 0 && <p>No entries yet. Add one above, or tell Friday: “I spent 12 dollars at the cafe”.</p>}
      <ul className="cards">
        {data?.entries.map((x) => (
          <li key={x.id}>
            <div className="row">
              <div>
                <strong>{x.kind === 'income' ? '+' : '−'}{x.amount.toLocaleString()} {x.currency}</strong> {x.who}
                <p className="muted">{x.day}{x.note ? ` · ${x.note}` : ''}</p>
              </div>
              <div className="actions">
                {x.kind === 'income' && x.who && <button type="button" onClick={() => makeInvoice(x)}>Invoice for {x.who}</button>}
                <button type="button" onClick={() => api(`/money/${x.id}`, 'DELETE').then(load).catch((e) => setError(e.message))}>
                  Delete<span className="sr-only"> entry {x.note || x.who || x.day}</span>
                </button>
              </div>
            </div>
          </li>
        ))}
      </ul>
      {invoice && (
        <>
          <h3>Invoice</h3>
          <textarea readOnly rows={10} value={invoice} aria-label="Invoice text" style={{ width: '100%' }} />
          <p className="muted">Copy this into your invoicing tool or an email. Nothing is sent from here.</p>
        </>
      )}
      <p><a href="/api/backup" download>Download a backup of all your data</a></p>
    </section>
  )
}
