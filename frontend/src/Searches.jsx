import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'

const SITES = ['indeed', 'linkedin', 'glassdoor', 'zip_recruiter', 'bdjobs', 'naukri', 'bayt', 'seek', 'hellowork', 'jooble', 'relocate_me', 'remotive', 'remoteok']
const SITE_NAMES = {
  indeed: 'Indeed', linkedin: 'LinkedIn', glassdoor: 'Glassdoor', zip_recruiter: 'ZipRecruiter', bdjobs: 'Bdjobs',
  naukri: 'Naukri', bayt: 'Bayt', seek: 'JobStreet / JobsDB / SEEK', hellowork: 'HelloWork', jooble: 'Jooble',
  relocate_me: 'Relocate.me', remotive: 'Remotive (remote only)', remoteok: 'Remote OK (remote only)',
}
const VISA = [
  ['any', 'Show all jobs'],
  ['open', 'Hide jobs that rule out foreign hires ("citizens only", "no sponsorship")'],
  ['sponsors', 'Only jobs that say they arrange your work permit or visa'],
]
const TYPES = ['fulltime', 'parttime', 'contract', 'internship', 'temporary']
const LISTS = ['search_terms', 'include_keywords', 'exclude_keywords', 'exclude_companies']

const EMPTY = {
  name: '', interval_hours: 0, search_terms: '', sites: ['remotive', 'remoteok', 'indeed'], country: 'usa', location: '',
  distance: 50, job_types: ['parttime', 'contract'], remote_only: true, hours_old: 72, results_wanted: 20, include_keywords: '',
  exclude_keywords: '', exclude_companies: '', min_salary: '', salary_currency: 'USD', hide_no_salary: false,
  visa: 'any',
}

const toForm = (search) => ({
  ...EMPTY,
  ...search.filters,
  ...Object.fromEntries(LISTS.map((k) => [k, (search.filters[k] ?? []).join(', ')])),
  min_salary: search.filters.min_salary ?? '',
  hours_old: search.filters.hours_old ?? '',
  name: search.name,
  interval_hours: search.interval_hours,
})

const toBody = ({ name, interval_hours, ...filters }) => ({
  name,
  interval_hours: Number(interval_hours),
  filters: {
    ...filters,
    ...Object.fromEntries(LISTS.map((k) => [k, filters[k].split(',').map((v) => v.trim()).filter(Boolean)])),
    min_salary: filters.min_salary === '' ? null : Number(filters.min_salary),
    hours_old: filters.hours_old === '' ? null : Number(filters.hours_old),
    distance: Number(filters.distance),
    results_wanted: Number(filters.results_wanted),
  },
})

export default function Searches({ newTerm }) {
  const [searches, setSearches] = useState(null)
  const [form, setForm] = useState(newTerm ? { ...EMPTY, name: newTerm, search_terms: newTerm } : EMPTY)
  const [editing, setEditing] = useState(null)
  const [formOpen, setFormOpen] = useState(Boolean(newTerm))
  const [error, setError] = useState('')
  const [alerts, setAlerts] = useState(null)
  const [alertMessage, setAlertMessage] = useState('')

  const load = useCallback(
    () => api('/searches').then(setSearches).catch((e) => setError(e.message)),
    [],
  )
  useEffect(() => {
    api('/alerts').then(setAlerts).catch((e) => setError(e.message))
  }, [])
  const testAlert = () => {
    setAlertMessage('Sending…')
    api('/alerts/test', 'POST')
      .then(() => setAlertMessage('Test message sent. Check Telegram.'))
      .catch((e) => setAlertMessage(e.message))
  }

  useEffect(() => {
    load()
    const timer = setInterval(load, 2000)
    return () => clearInterval(timer)
  }, [load])

  const act = async (work) => {
    setError('')
    try {
      await work()
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  const reset = () => {
    setFormOpen(false)
    setEditing(null)
    setForm(EMPTY)
  }

  const save = (event) => {
    event.preventDefault()
    act(async () => {
      await api(editing ? `/searches/${editing}` : '/searches', editing ? 'PUT' : 'POST', toBody(form))
      reset()
    })
  }

  const run = (search) => act(() => api(`/searches/${search.id}/run`, 'POST'))

  const remove = (search) => {
    if (window.confirm(`Delete the search "${search.name}"? Jobs already found stay in your list.`)) {
      act(() => api(`/searches/${search.id}`, 'DELETE'))
      if (editing === search.id) reset()
    }
  }

  const field = (name, label, props = {}) => (
    <label>
      {label}
      <input value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} {...props} />
    </label>
  )
  const checkbox = (name, label) => (
    <label className="check">
      <input type="checkbox" checked={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.checked })} /> {label}
    </label>
  )
  const group = (name, legend, options, names = {}) => (
    <fieldset>
      <legend>{legend}</legend>
      {options.map((option) => (
        <label className="check" key={option}>
          <input
            type="checkbox"
            checked={form[name].includes(option)}
            onChange={(e) =>
              setForm({ ...form, [name]: e.target.checked ? [...form[name], option] : form[name].filter((v) => v !== option) })
            }
          />{' '}
          {names[option] ?? option}
        </label>
      ))}
    </fieldset>
  )

  return (
    <section>
      {error && <p className="error" role="alert">{error}</p>}
      {alerts && (
        <div className="toolbar">
          <span>
            {alerts.configured
              ? `Telegram alerts are on for new jobs (at ${alerts.min_score}% fit or more once you have a profile).`
              : <>Telegram alerts are off. Add your bot on the <a href="#/settings">Settings page</a>.</>}
          </span>
          {alerts.configured && <button onClick={testAlert}>Send test message</button>}
          <span role="status">{alertMessage}</span>
        </div>
      )}
      {searches?.length === 0 && <p>No searches yet. Create your first one below.</p>}
      <ul className="cards">
        {searches?.map((s) => {
          const busy = s.running
          return (
            <li key={s.id}>
              <div className="row">
                <div>
                  <strong>{s.name}</strong>
                  <p>{s.filters.search_terms.join(', ')} · {s.filters.country} · {s.interval_hours ? `every ${s.interval_hours} h` : 'manual'}</p>
                  <p className="meta">
                    {busy ? 'Running… this can take a few minutes.' : s.last_run ? `Last run found ${s.last_run.found}, added ${s.last_run.added} new.` : 'Not run yet.'}
                  </p>
                  {busy && (
                    <ul className="progress" aria-label="Progress by site">
                      {Object.entries(s.progress).map(([site, state]) => <li key={site} className={state}>{site}: {state}</li>)}
                    </ul>
                  )}
                  {!busy && s.last_run?.messages.map((m) => <p className="warning" key={m}>{m}</p>)}
                </div>
                <div className="actions">
                  <button disabled={busy} onClick={() => run(s)}>Run now</button>
                  <a className="button" href={`#/jobs?search=${s.id}`}>View jobs</a>
                  <button onClick={() => { setEditing(s.id); setForm(toForm(s)); setFormOpen(true); requestAnimationFrame(() => { const el = document.getElementById('search-form'); el.scrollIntoView(); el.querySelector('input').focus() }) }}>Edit</button>
                  <button onClick={() => remove(s)}>Delete</button>
                </div>
              </div>
            </li>
          )
        })}
      </ul>

      <details className="fold" open={formOpen || searches?.length === 0} onToggle={(e) => setFormOpen(e.currentTarget.open)}>
      <summary>{editing ? 'Edit search' : 'New search'}</summary>
      <form id="search-form" onSubmit={save}>
        <div className="grid">
          {field('name', 'Name', { required: true, maxLength: 80 })}
          {field('search_terms', 'Job titles (comma separated)', { required: true, placeholder: 'python developer, backend engineer' })}
          {field('country', 'Country', { required: true, placeholder: 'usa, uk, bangladesh, germany' })}
          {field('location', 'City or area (optional)')}
          {field('distance', 'Distance (miles)', { type: 'number', min: 0, max: 500 })}
          {field('hours_old', 'Posted within (hours)', { type: 'number', min: 1 })}
          {field('results_wanted', 'Results per site and title', { type: 'number', min: 1, max: 100 })}
          {field('include_keywords', 'Must mention any of')}
          {field('exclude_keywords', 'Must not mention')}
          {field('exclude_companies', 'Skip these companies')}
          {field('min_salary', 'Minimum yearly pay', { type: 'number', min: 0 })}
          {field('salary_currency', 'Pay currency', { maxLength: 3 })}
          <label>
            Run automatically
            <select value={form.interval_hours} onChange={(e) => setForm({ ...form, interval_hours: e.target.value })}>
              <option value="0">No, only when I click</option>
              {[6, 12, 24, 48, 168].map((h) => <option key={h} value={h}>Every {h} hours</option>)}
            </select>
          </label>
        </div>
        {group('sites', 'Sites', SITES, SITE_NAMES)}
        <p className="meta">
          JobStreet covers Malaysia, Singapore, Indonesia and the Philippines; JobsDB covers Thailand and Hong Kong.
          Jooble needs a key for each country on the Settings page. Relocate.me lists jobs that come with relocation
          and visa support; its jobs are often weeks old, so leave “Posted within” empty for it.
        </p>
        {group('job_types', 'Job types (none ticked means all)', TYPES)}
        <fieldset>
          <legend>Options</legend>
          {checkbox('remote_only', 'Remote only')}
          {checkbox('hide_no_salary', 'Hide jobs with no pay listed')}
        </fieldset>
        <fieldset>
          <legend>Work permit and visa</legend>
          {VISA.map(([value, label]) => (
            <label className="check" key={value}>
              <input type="radio" name="visa" value={value} checked={form.visa === value} onChange={() => setForm({ ...form, visa: value })} /> {label}
            </label>
          ))}
          <p className="meta">Most adverts never mention it, even when the employer would arrange it, so the middle choice keeps those.</p>
        </fieldset>
        <button type="submit" className="primary">{editing ? 'Save changes' : 'Create search'}</button>
        {editing && <button type="button" onClick={reset}>Cancel</button>}
      </form>
      </details>
    </section>
  )
}
