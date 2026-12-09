import { useEffect, useState } from 'react'
import { api } from './api.js'

const FIELDS = [
  ['full_name', 'Full name', 'text', 'name'],
  ['email', 'Email', 'email', 'email'],
  ['phone', 'Phone', 'tel', 'tel'],
  ['linkedin', 'LinkedIn link', 'url', 'url'],
  ['location', 'City and country', 'text', 'off'],
]

export default function ApplicantDetails() {
  const [form, setForm] = useState(null)
  const [cv, setCv] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api('/applicant').then((d) => { setForm(d.details); setCv(d.cv) }).catch((e) => setError(e.message))
  }, [])

  const act = async (work, done) => {
    setError('')
    setMessage('')
    try {
      await work()
      setMessage(done)
    } catch (e) {
      setError(e.message)
    }
  }

  const save = (event) => {
    event.preventDefault()
    act(() => api('/applicant', 'PUT', form), 'Application details saved.')
  }

  const upload = (event) => {
    const input = event.target
    const body = new FormData()
    body.append('file', input.files[0])
    act(async () => {
      const response = await fetch('/api/applicant/cv', { method: 'POST', body })
      const data = await response.json().catch(() => ({}))
      input.value = ''
      if (!response.ok) throw new Error(data.detail || `Upload failed (${response.status})`)
      setCv(data.cv)
    }, 'CV file saved.')
  }

  if (!form) return error ? <p className="error" role="alert">{error}</p> : null

  return (
    <form className="panel" onSubmit={save}>
      <h2>Application details</h2>
      <p className="muted">Used to fill application forms. Kept on this computer and never sent to the AI model, except your name in cover letter drafts.</p>
      <div className="grid">
        {FIELDS.map(([name, label, type, autoComplete]) => (
          <label key={name}>
            {label}
            <input type={type} autoComplete={autoComplete} value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} />
          </label>
        ))}
        <label>
          CV file to attach (PDF or DOCX){cv && `: ${cv} saved`}
          <input type="file" accept=".pdf,.docx" onChange={upload} />
        </label>
      </div>
      <p className="actions">
        <button type="submit" className="primary">Save details</button>
        {cv && <button type="button" onClick={() => window.confirm('Remove the saved CV file?') && act(async () => { await api('/applicant/cv', 'DELETE'); setCv('') }, 'CV file removed.')}>Remove CV file</button>}
      </p>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  )
}
