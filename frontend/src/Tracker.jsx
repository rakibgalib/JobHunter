import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import { STATUSES } from './Jobs.jsx'
import { web } from './ui.jsx'

const STAGES = ['saved', 'applied', 'interview', 'offer', 'rejected']
const LIMIT = 200 // the most the jobs API returns at once

export default function Tracker() {
  const [groups, setGroups] = useState(null)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [applications, setApplications] = useState([])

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
    api('/applications').then(setApplications).catch((e) => setError(e.message))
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

      {groups && (
        <div className="board">
          {groups.map((g) => (
            <div
              key={g.stage}
              className="column panel"
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault()
                const id = Number(e.dataTransfer.getData('text/job'))
                const job = groups.flatMap((x) => x.items).find((j) => j.id === id)
                if (job && job.status !== g.stage) move(job, g.stage)
              }}
            >
              <h2>{g.stage} <span className="muted">{g.total}</span></h2>
              {g.total > LIMIT && <p className="muted">Showing the newest {LIMIT}.</p>}
              <ul className="cards">
                {g.items.map((job) => (
                  <li key={job.id} draggable onDragStart={(e) => e.dataTransfer.setData('text/job', job.id)}>
                    <strong>{job.title}</strong>
                    <p className="muted">{[job.company, job.location].filter(Boolean).join(' · ')}</p>
                    <div className="actions">
                      <select aria-label={`Status of ${job.title}`} value={job.status} onChange={(e) => move(job, e.target.value)}>
                        {STATUSES.map((s) => <option key={s}>{s}</option>)}
                      </select>
                      {web(job.url) && <a href={job.url} target="_blank" rel="noreferrer">Posting<span className="sr-only">: {job.title}</span></a>}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
      {applications.length > 0 && (
        <>
          <h2>Application log</h2>
          <ul className="cards">
            {applications.map((a) => (
              <li key={a.job_id} className="row">
                <div>
                  <strong>{a.job.title}</strong>
                  <p className="muted">{a.job.company}</p>
                </div>
                <span className="muted">{a.status} · {new Date(`${a.updated_at}Z`).toLocaleDateString()}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
