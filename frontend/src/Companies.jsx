import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

const REGIONS = ['relocation', 'worldwide', 'asia-pacific', 'europe', 'americas', 'americas-europe', 'other']
const PAGE = 30
const web = (url) => /^https?:\/\//i.test(url)

export default function Companies() {
  const [query, setQuery] = useState({ q: '', region: '', following: false })
  const [offset, setOffset] = useState(0)
  const [data, setData] = useState(null)
  const [pending, setPending] = useState({})
  const [syncing, setSyncing] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => {
    const params = new URLSearchParams({ ...query, limit: PAGE, offset })
    return api(`/companies?${params}`).then(setData).catch((e) => setError(e.message))
  }, [query, offset])

  useEffect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [load])

  const change = (patch) => {
    setOffset(0)
    setQuery({ ...query, ...patch })
  }

  const act = async (work) => {
    setError('')
    try {
      await work()
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  const sync = async () => {
    setSyncing(true)
    setMessage('')
    await act(async () => {
      const { companies } = await api('/companies/sync', 'POST')
      setMessage(`Loaded ${companies} companies.`)
    })
    setSyncing(false)
  }

  const check = (company) => {
    // remember the old timestamp, so the card shows "Checking" until a newer one arrives
    setPending((p) => ({ ...p, [company.slug]: company.checked_at ?? '' }))
    act(() => api(`/companies/${company.slug}/check`, 'POST'))
  }

  return (
    <section>
      <p>
        Remote-friendly companies from the community list remoteintech/remote-jobs, and companies that hire from abroad
        and help you relocate (region “relocation”) from AndrewStetsenko/tech-jobs-with-relocation. Details can be out of date.
      </p>
      <div className="toolbar">
        <input type="search" aria-label="Company name" placeholder="Company name" value={query.q} onChange={(e) => change({ q: e.target.value })} />
        <select aria-label="Region" value={query.region} onChange={(e) => change({ region: e.target.value })}>
          <option value="">All regions</option>
          {REGIONS.map((r) => <option key={r}>{r}</option>)}
        </select>
        <label className="check"><input type="checkbox" checked={query.following} onChange={(e) => change({ following: e.target.checked })} /> Followed only</label>
        <button onClick={sync} disabled={syncing}>{syncing ? 'Downloading…' : 'Update company list'}</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {message && <p role="status">{message}</p>}
      {data?.total === 0 && <p>No companies to show. Press “Update company list” the first time.</p>}

      <ul className="cards">
        {data?.items.map((c) => {
          const checking = pending[c.slug] !== undefined && pending[c.slug] === (c.checked_at ?? '')
          return (
            <li key={c.slug}>
              <div className="row">
                <div>
                  <strong>{c.title}</strong>
                  <p className="meta">{[c.region, c.remote_policy, c.size].filter(Boolean).map((t) => <span key={t}>{t}</span>)}</p>
                  {c.matched.length > 0 && <p className="fit">Uses your skills: {c.matched.join(', ')}</p>}
                  <p className="meta">{checking ? 'Checking…' : c.result}</p>
                </div>
                <div className="actions">
                  <button disabled={checking} onClick={() => check(c)}>Check openings</button>
                  <button aria-pressed={c.following} onClick={() => act(() => api(`/companies/${c.slug}`, 'PATCH', { following: !c.following }))}>
                    {c.following ? 'Following' : 'Follow'}
                  </button>
                  {web(c.careers_url) && <a href={c.careers_url} target="_blank" rel="noreferrer">Careers page</a>}
                </div>
              </div>
            </li>
          )
        })}
      </ul>

      {data?.total > PAGE && (
        <div className="toolbar">
          <button disabled={offset === 0} onClick={() => setOffset(offset - PAGE)}>Previous</button>
          <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total}</span>
          <button disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Next</button>
        </div>
      )}
    </section>
  )
}
