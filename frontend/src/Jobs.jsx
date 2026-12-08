import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

export const STATUSES = ['new', 'saved', 'applied', 'interview', 'offer', 'rejected', 'hidden']
const PAGE = 50

const pay = (job) => {
  const values = [job.salary_min, job.salary_max].filter(Boolean).map((v) => Math.round(v).toLocaleString())
  return values.length ? `${job.currency} ${values.join(' – ')} / year` : ''
}

export default function Jobs({ searchId, setSearchId }) {
  const [query, setQuery] = useState({ q: '', status: '', remote: false, sort: 'fit', min_score: 0 })
  const [offset, setOffset] = useState(0)
  const [data, setData] = useState(null)
  const [searches, setSearches] = useState([])
  const [open, setOpen] = useState(null)
  const [error, setError] = useState('')
  const [scoring, setScoring] = useState(false)
  const [message, setMessage] = useState('')

  const filterParams = useCallback(() => {
    const params = new URLSearchParams()
    if (query.q) params.set('q', query.q)
    if (query.status) params.set('status', query.status)
    if (query.remote) params.set('remote', 'true')
    if (searchId) params.set('search_id', searchId)
    return params
  }, [query.q, query.status, query.remote, searchId])

  const load = useCallback(async () => {
    const params = filterParams()
    params.set('limit', PAGE)
    params.set('offset', offset)
    params.set('sort', query.sort)
    params.set('min_score', query.min_score)
    try {
      setData(await api(`/jobs?${params}`))
      setError('')
    } catch (e) {
      setError(e.message)
    }
  }, [filterParams, query.sort, query.min_score, offset])

  useEffect(() => {
    load()
  }, [load])
  useEffect(() => {
    api('/searches').then(setSearches).catch((e) => setError(e.message))
  }, [])

  const change = (patch) => {
    setOffset(0)
    setQuery({ ...query, ...patch })
  }

  const toggle = async (job) => {
    if (open?.id === job.id) return setOpen(null)
    try {
      setOpen(await api(`/jobs/${job.id}`))
    } catch (e) {
      setError(e.message)
    }
  }

  const setStatus = async (job, status) => {
    try {
      await api(`/jobs/${job.id}`, 'PATCH', { status })
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  const scoreWithClaude = async () => {
    setScoring(true)
    setMessage('')
    setError('')
    try {
      const { scored } = await api(`/jobs/score?${filterParams()}`, 'POST')
      await load()
      setMessage(scored ? `Claude scored ${scored} jobs.` : 'Nothing left to score: the rest are already scored or have no description.')
    } catch (e) {
      setError(e.message)
    } finally {
      setScoring(false)
    }
  }

  return (
    <section>
      <div className="toolbar">
        <input type="search" aria-label="Find in results" placeholder="Title, company or place" value={query.q} onChange={(e) => change({ q: e.target.value })} />
        <select aria-label="Saved search" value={searchId} onChange={(e) => { setOffset(0); setSearchId(e.target.value) }}>
          <option value="">All searches</option>
          {searches.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <select aria-label="Status" value={query.status} onChange={(e) => change({ status: e.target.value })}>
          <option value="">Any status (not hidden)</option>
          {STATUSES.map((s) => <option key={s}>{s}</option>)}
        </select>
        <label className="check"><input type="checkbox" checked={query.remote} onChange={(e) => change({ remote: e.target.checked })} /> Remote only</label>
        <button onClick={load}>Refresh</button>
      </div>

      {data && !data.has_profile && <p>Upload your CV on the Profile page to see how well each job fits you.</p>}
      {data?.has_profile && (
        <div className="toolbar">
          <select aria-label="Sort" value={query.sort} onChange={(e) => change({ sort: e.target.value })}>
            <option value="fit">Best fit first</option>
            <option value="newest">Newest first</option>
          </select>
          <select aria-label="Minimum fit" value={query.min_score} onChange={(e) => change({ min_score: Number(e.target.value) })}>
            <option value={0}>Any fit</option>
            {[30, 50, 70].map((n) => <option key={n} value={n}>Fit {n}% or more</option>)}
          </select>
          {data.ai_available && (
            <button onClick={scoreWithClaude} disabled={scoring} title="Sends your profile and up to 10 job adverts to Claude. API use is billed.">
              {scoring ? 'Scoring…' : 'Score top 10 with Claude'}
            </button>
          )}
        </div>
      )}
      {message && <p role="status">{message}</p>}

      {error && <p className="error" role="alert">{error}</p>}
      {!data && !error && <p>Loading…</p>}
      {data?.total === 0 && <p>No jobs to show. Loosen the filters, or run a search on the Searches page.</p>}

      <ul className="cards">
        {data?.items.map((job) => (
          <li key={job.id}>
            <div className="row">
              <div>
                <button className="title" aria-expanded={open?.id === job.id} onClick={() => toggle(job)}>{job.title}</button>
                <p>{[job.company, job.location].filter(Boolean).join(' · ')}</p>
                {job.score !== null && (
                  <p className="fit">
                    <strong>{job.score}% fit</strong> ({job.scored_by}) {job.score_reason}
                  </p>
                )}
                <p className="meta">
                  {[job.site, job.job_type, job.is_remote && 'remote', pay(job), job.visa !== 'unknown' && `visa: ${job.visa}`, job.date_posted]
                    .filter(Boolean)
                    .map((tag) => <span key={tag}>{tag}</span>)}
                </p>
              </div>
              <div className="actions">
                <select aria-label={`Status of ${job.title}`} value={job.status} onChange={(e) => setStatus(job, e.target.value)}>
                  {STATUSES.map((s) => <option key={s}>{s}</option>)}
                </select>
                {/^https?:\/\//i.test(job.url) && <a href={job.url} target="_blank" rel="noreferrer">Open posting</a>}
              </div>
            </div>
            {open?.id === job.id && <pre>{open.description || 'This site did not provide a description. Open the posting to read it.'}</pre>}
          </li>
        ))}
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
