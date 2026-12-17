import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

export default function Documents() {
  const [docs, setDocs] = useState(null)
  const [query, setQuery] = useState('')
  const [found, setFound] = useState(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => api('/documents').then(setDocs).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])

  const upload = async (e) => {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file) return
    setError('')
    const body = new FormData()
    body.append('file', file)
    const response = await fetch('/api/documents', { method: 'POST', body })
    if (!response.ok) return setError((await response.json().catch(() => ({}))).detail || 'Upload failed')
    setMessage(`Added ${file.name}.`)
    load()
  }

  const search = async (e) => {
    e.preventDefault()
    setError('')
    try {
      setFound(await api(`/documents/search?q=${encodeURIComponent(query)}`))
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <section>
      <p>Add contracts, receipts or notes (PDF, DOCX, TXT). Then search here, or ask Friday: “when does my lease end?”. Text stays on this computer until you ask Friday a question that needs a passage.</p>
      <label className="button">Add a document <input type="file" accept=".pdf,.docx,.txt,.md" onChange={upload} /></label>
      <form onSubmit={search} className="toolbar" role="search">
        <input type="search" aria-label="Search documents" required minLength={2} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="lease end date" />
        <button type="submit">Search</button>
      </form>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {found?.length === 0 && <p>No passage matches “{query}”.</p>}
      <ul className="cards">
        {found?.map((f, i) => <li key={i}><strong>{f.document}</strong><p className="muted">{f.passage}</p></li>)}
      </ul>
      <h3>Your documents</h3>
      {!docs && !error && <p>Loading…</p>}
      {docs?.length === 0 && <p>No documents yet.</p>}
      <ul className="cards">
        {docs?.map((d) => (
          <li key={d.id}>
            <div className="row">
              <div><strong>{d.name}</strong> <span className="muted">{d.characters.toLocaleString()} characters</span></div>
              <button type="button" onClick={() => api(`/documents/${d.id}`, 'DELETE').then(load).catch((e) => setError(e.message))}>
                Delete<span className="sr-only"> {d.name}</span>
              </button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
