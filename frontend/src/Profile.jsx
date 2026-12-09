import { useEffect, useState } from 'react'
import ApplicantDetails from './ApplicantDetails.jsx'
import { api } from './api.js'

const LISTS = [
  ['skills', 'Skills'],
  ['past_titles', 'Past job titles'],
  ['education', 'Education'],
  ['languages', 'Languages'],
]

// lists are edited as one entry per line, because entries often contain commas
const toForm = (p) => ({ ...p, years_experience: p.years_experience ?? '', ...Object.fromEntries(LISTS.map(([k]) => [k, p[k].join('\n')])) })
const toBody = (f) => ({
  ...f,
  years_experience: f.years_experience === '' ? null : Number(f.years_experience),
  ...Object.fromEntries(LISTS.map(([k]) => [k, f[k].split('\n').map((v) => v.trim()).filter(Boolean)])),
})

export default function Profile() {
  const [info, setInfo] = useState(null)
  const [form, setForm] = useState(null)
  const [file, setFile] = useState(null)
  const [useAi, setUseAi] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api('/profile')
      .then((data) => {
        setInfo(data)
        setUseAi(data.ai_available)
        setForm(data.profile && toForm(data.profile))
      })
      .catch((e) => setError(e.message))
  }, [])

  const act = async (work, done) => {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      await work()
      setMessage(done)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const upload = (event) => {
    event.preventDefault()
    const body = new FormData()
    body.append('file', file)
    body.append('use_ai', useAi)
    act(async () => {
      const response = await fetch('/api/profile/upload', { method: 'POST', body })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || `Upload failed (${response.status})`)
      setForm(toForm(data))
    }, 'CV read. Check the details below and correct anything wrong.')
  }

  const save = (event) => {
    event.preventDefault()
    act(() => api('/profile', 'PUT', toBody(form)), 'Profile saved.')
  }

  const remove = () => {
    if (window.confirm('Delete your saved profile?')) {
      act(async () => {
        await api('/profile', 'DELETE')
        setForm(null)
      }, 'Profile deleted.')
    }
  }

  const input = (name, label, props = {}) => (
    <label>
      {label}
      <input value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} {...props} />
    </label>
  )

  return (
    <section>
      <form onSubmit={upload} className="plain">
        <h2>Upload your CV</h2>
        <p>PDF or DOCX. For LinkedIn, open your profile, choose “Save to PDF” and upload that file.</p>
        <div className="toolbar">
          <input type="file" accept=".pdf,.docx" aria-label="CV file" required onChange={(e) => setFile(e.target.files[0])} />
          <label className="check">
            <input type="checkbox" checked={useAi} disabled={!info?.ai_available} onChange={(e) => setUseAi(e.target.checked)} /> Read with AI
          </label>
          <button type="submit" className="primary" disabled={busy || !file}>{busy ? 'Working…' : 'Read CV'}</button>
        </div>
        <p className="muted">
          {!info?.ai_available
            ? <>No AI key found, so only technology keywords are matched. Add one on the <a href="#/settings">Settings page</a>.</>
            : useAi
              ? `The CV text is sent to the AI model ${info.ai_model} with emails, phone numbers and links removed. Your name and employers are still included. Its provider may bill you, and some may keep what you send.`
              : 'Nothing leaves this computer. Only technology keywords are matched.'}
        </p>
      </form>

      {error && <p className="error" role="alert">{error}</p>}
      {message && <p role="status">{message}</p>}

      {form && (
        <>
          <h2>Suggested roles</h2>
          {form.roles.length === 0 && <p>No roles suggested. Create a search by hand on the Searches page.</p>}
          <ul className="cards">
            {form.roles.map((role) => (
              <li key={role.title}>
                <div className="row">
                  <div>
                    <strong>{role.title}</strong>
                    <p>{role.reason}</p>
                    {role.missing_skills.length > 0 && <p className="meta">Often also asked for: {role.missing_skills.join(', ')}</p>}
                  </div>
                  <a className="button" href={`#/searches?term=${encodeURIComponent(role.title)}`}>Create search</a>
                </div>
              </li>
            ))}
          </ul>

          <form onSubmit={save}>
            <h2>Your details</h2>
            <div className="grid">
              {input('headline', 'Headline')}
              {input('seniority', 'Level')}
              {input('years_experience', 'Years of experience', { type: 'number', min: 0, step: 0.5 })}
              {input('location', 'Location')}
              {input('linkedin_url', 'LinkedIn link (reference only)', { type: 'url', maxLength: 300 })}
              {LISTS.map(([name, label]) => (
                <label key={name}>
                  {label} (one per line)
                  <textarea rows={6} value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} />
                </label>
              ))}
            </div>
            <p><button type="submit" className="primary" disabled={busy}>Save profile</button> <button type="button" onClick={remove} disabled={busy}>Delete profile</button></p>
          </form>
        </>
      )}
      <ApplicantDetails />
    </section>
  )
}
