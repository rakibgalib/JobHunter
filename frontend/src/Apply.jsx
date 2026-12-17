import { useEffect, useState } from 'react'
import { api } from './api.js'
import { web } from './ui.jsx'

/** Prepare one application. Nothing is ever sent from here: you press submit on the employer's page. */
export default function Apply({ jobId }) {
  const [data, setData] = useState(null)
  const [letter, setLetter] = useState('')
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const show = (result) => {
    setData(result)
    setLetter(result.cover_letter)
  }

  const act = async (label, work, done = '') => {
    setBusy(label)
    setError('')
    setMessage('')
    try {
      show(await work())
      setMessage(done)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy('')
    }
  }

  useEffect(() => {
    api(`/applications/${jobId}`, 'POST').then(show).catch((e) => setError(e.message))
  }, [jobId])

  const save = () => api(`/applications/${jobId}`, 'PUT', { cover_letter: letter })

  if (!data) return error ? <p className="error" role="alert">{error}</p> : <p role="status">Preparing…</p>

  const { job } = data
  const mail = `mailto:${data.email_to}?subject=${encodeURIComponent(`Application: ${job.title}`)}&body=${encodeURIComponent(letter)}`

  return (
    <div className="apply panel">
      <h3>Application <span className="muted">({data.status})</span></h3>
      {data.missing.length > 0 && <p className="warning">Add your {data.missing.join(' and ')} under <a href="#/profile">application details</a>.</p>}
      {!data.has_cv && <p className="warning">No CV file saved. Add it under <a href="#/profile">application details</a>.</p>}

      <label>
        Cover letter
        <textarea rows={9} maxLength={8000} value={letter} onChange={(e) => setLetter(e.target.value)} />
      </label>
      <div className="actions">
        <button disabled={Boolean(busy)} onClick={() => act('save', save, 'Saved.')}>Save</button>
        {data.ai_available && (
          <button
            disabled={Boolean(busy)}
            title="Sends your profile and this advert to the AI model. Its provider may bill you."
            onClick={() => act('cv', () => api(`/applications/${jobId}/cv-write`, 'POST'), 'Tailored CV written. Check every line against your real CV.')}
          >
            {busy === 'cv' ? 'Tailoring…' : 'Tailor my CV'}
          </button>
        )}
        {data.ai_available && (
          <button
            disabled={Boolean(busy)}
            title="Sends your profile and this advert to the AI model. Its provider may bill you."
            onClick={() => (!letter.trim() || window.confirm('Replace the current letter?')) && act('write', () => api(`/applications/${jobId}/write`, 'POST'), 'Draft written. Read it before using it.')}
          >
            {busy === 'write' ? 'Writing…' : 'Draft with AI'}
          </button>
        )}
      </div>

      {data.tailored_cv && (
        <label>
          Tailored CV (copy into your CV file)
          <textarea readOnly rows={12} value={data.tailored_cv} />
        </label>
      )}

      {data.questions.length > 0 && (
        <>
          <p className="warning">The advert asks for things I do not know. Answer them yourself:</p>
          <ul>{data.questions.map((q) => <li key={q}>{q}</li>)}</ul>
        </>
      )}

      <div className="actions">
        {data.form && (
          <button className="primary" disabled={Boolean(busy) || data.missing.length > 0} onClick={() => act('fill', async () => { await save(); return api(`/applications/${jobId}/fill`, 'POST') }, 'Check every field in the Edge window, then press submit there.')}>
            {busy === 'fill' ? 'Opening Edge…' : 'Fill the form'}
          </button>
        )}
        {data.email_to && <a className="button" href={mail}>Email {data.email_to}</a>}
        {web(job.url) && <a className="button" href={job.url} target="_blank" rel="noreferrer">Open posting</a>}
        {data.status !== 'submitted' && (
          <button disabled={Boolean(busy)} onClick={() => act('sent', () => api(`/applications/${jobId}/submitted`, 'POST'), 'Logged as applied.')}>I submitted it</button>
        )}
      </div>
      {data.email_to && <p className="muted">The email opens in your mail app. Attach your CV there before sending.</p>}
      {!data.form && !data.email_to && <p className="muted">This site is not filled automatically. Open the posting and paste your letter there.</p>}
      {data.filled.length > 0 && <p className="muted">Filled last time: {data.filled.join(', ')}.</p>}
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
