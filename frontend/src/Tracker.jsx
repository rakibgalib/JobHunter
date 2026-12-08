import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import { STATUSES } from './Jobs.jsx'

const STAGES = ['saved', 'applied', 'interview', 'offer', 'rejected']
const LIMIT = 200 // the most the jobs API returns at once

export default function Tracker() {
  const [groups, setGroups] = useState(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const results = await Promise.all(STAGES.map((s) => api(`/jobs?status=${s}&sort=newest&limit=${LIMIT}`)))
      setGroups(STAGES.map((stage, i) => ({ stage, ...results[i] })))
    } catch (e) {
      setError(e.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const move = async (job, status) => {
    setError('')
    setMessage('')
    try {
      await api(`/jobs/${job.id}`, 'PATCH', { status })
      await load()
      setMessage(`Moved “${job.title}” to ${status}.`)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <section>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!groups && !error && <p>Loading…</p>}
      {groups?.every((g) => g.total === 0) && <p>Nothing to track yet. Set a job’s status to “saved” or “applied” on the Jobs page.</p>}

      {groups?.some((g) => g.total > 0) && (
        <p><a href="/api/jobs/export" download>Download as CSV</a></p>
      )}

      {groups?.filter((g) => g.total > 0).map((g) => (
        <div key={g.stage}>
          <h2>{g.stage[0].toUpperCase() + g.stage.slice(1)} ({g.total})</h2>
          {g.total > LIMIT && <p className="meta">Showing the newest {LIMIT}.</p>}
          <ul className="cards">
            {g.items.map((job) => (
              <li key={job.id}>
                <div className="row">
                  <div>
                    <strong>{job.title}</strong>
                    <p>{[job.company, job.location].filter(Boolean).join(' · ')}</p>
                  </div>
                  <div className="actions">
                    <select aria-label={`Status of ${job.title}`} value={job.status} onChange={(e) => move(job, e.target.value)}>
                      {STATUSES.map((s) => <option key={s}>{s}</option>)}
                    </select>
                    {/^https?:\/\//i.test(job.url) && <a href={job.url} target="_blank" rel="noreferrer">Open posting</a>}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}
