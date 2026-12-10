import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import Apply from './Apply.jsx'

export const web = (url) => /^https?:\/\//i.test(url)

export const pay = (job) => {
  const values = [job.salary_min, job.salary_max].filter(Boolean).map((v) => Math.round(v).toLocaleString())
  return values.length ? `${job.currency} ${values.join(' – ')} / year` : ''
}

// whether the advert says the employer arranges your work permit or visa
export const visa = (job) => ({ yes: 'sponsors visa', no: 'no visa sponsorship', unknown: 'visa not mentioned' })[job.visa] ?? ''

export function Reactor({ busy, state = 'idle' }) {
  return (
    <svg className={`reactor ${state}${busy ? ' busy' : ''}`} viewBox="0 0 200 200" aria-hidden="true">
      <circle className="ring outer" cx="100" cy="100" r="92" />
      <circle className="ring ticks" cx="100" cy="100" r="76" />
      <circle className="ring inner" cx="100" cy="100" r="58" />
      <path className="tri" d="M100 62 L133 119 L67 119 Z" />
      <circle className="core" cx="100" cy="100" r="17" />
    </svg>
  )
}

export function Fit({ score }) {
  if (score === null || score === undefined) return null
  return (
    <span className={`fit ${score >= 70 ? 'high' : score >= 40 ? 'mid' : 'low'}`}>
      {score}%<span className="sr-only"> fit</span>
    </span>
  )
}

export function Tags({ items }) {
  return (
    <p className="meta">
      {items.filter(Boolean).map((tag) => <span key={tag}>{tag}</span>)}
    </p>
  )
}

/** The full advert in a side panel. The browser handles focus and Escape. */
export function JobDrawer({ job, onClose, children, applyNow = false }) {
  const dialog = useRef(null)
  const [full, setFull] = useState(null)
  const [error, setError] = useState('')
  const [applying, setApplying] = useState(applyNow)

  useEffect(() => {
    const node = dialog.current
    if (!node.open) node.showModal()
  }, [])
  useEffect(() => {
    let stale = false
    api(`/jobs/${job.id}`)
      .then((data) => !stale && setFull(data))
      .catch((e) => !stale && setError(e.message))
    return () => { stale = true }
  }, [job.id])

  return (
    <dialog ref={dialog} className="drawer" aria-labelledby="drawer-title" onClose={onClose}>
      <div className="row">
        <div>
          <h2 id="drawer-title">{job.title}</h2>
          <p>{[job.company, job.location].filter(Boolean).join(' · ')}</p>
        </div>
        <button onClick={() => dialog.current.close()}>Close</button>
      </div>
      {job.score !== null && <p className="reason"><Fit score={job.score} /> {job.score_reason} <span className="muted">({job.scored_by})</span></p>}
      <Tags items={[job.site, job.job_type, job.is_remote && 'remote', pay(job), visa(job), job.date_posted]} />
      <div className="actions">
        {children}
        {!applying && <button onClick={() => setApplying(true)}>Prepare application</button>}
        {web(job.url) && <a className="button primary" href={job.url} target="_blank" rel="noreferrer">Open posting</a>}
      </div>
      {applying && <Apply jobId={job.id} />}
      {error && <p className="error" role="alert">{error}</p>}
      {!full && !error && <p role="status">Loading…</p>}
      {full && <pre>{full.description || 'This site did not provide a description. Open the posting to read it.'}</pre>}
    </dialog>
  )
}
