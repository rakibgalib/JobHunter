import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import Assistant from './Assistant.jsx'
import { Fit, JobDrawer, Reactor } from './ui.jsx'
import { useVoice } from './voice.js'

const STAGES = ['saved', 'applied', 'interview', 'offer']
const STATE_TEXT = { idle: 'Hold Space or click to talk', listening: 'Listening…', thinking: 'Thinking…', speaking: 'Speaking. Press Esc to stop' }
// Space keeps its usual job on these
const USES_SPACE = 'input, textarea, select, button, a, [role=log], dialog'

const greeting = (name) => {
  const hour = new Date().getHours()
  const part = hour < 12 ? 'morning' : hour < 18 ? 'afternoon' : 'evening'
  return `Good ${part}${name ? `, ${name}` : ''}.`
}

function briefing(data) {
  if (data.total === 0) return 'No jobs yet. Create a search and I will start collecting them.'
  const parts = [data.new_today ? `${data.new_today} new ${data.new_today === 1 ? 'job' : 'jobs'} in the last 24 hours.` : 'Nothing new in the last 24 hours.']
  const { interview, saved } = data.counts
  if (interview) parts.push(`${interview} at interview stage.`)
  if (saved) parts.push(`${saved} saved and not yet applied for.`)
  return parts.join(' ')
}

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [open, setOpen] = useState(null)
  const [thinking, setThinking] = useState(false)
  const [canTalk, setCanTalk] = useState(false)
  const [settings, setSettings] = useState(null)
  const [summary, setSummary] = useState(null)
  const voice = useVoice(settings?.language)
  const send = useRef(null)
  const { listen, stop, hush } = voice
  const heard = useCallback((text) => send.current?.(text), [])

  useEffect(() => {
    if (!canTalk) return undefined
    let holding = false
    const down = (event) => {
      if (event.key === 'Escape') hush()
      if (event.code !== 'Space' || event.ctrlKey || event.altKey || event.metaKey || event.target.closest?.(USES_SPACE)) return
      event.preventDefault()
      if (event.repeat) return
      holding = true
      listen(heard, { hold: true })
    }
    const release = () => {
      if (!holding) return
      holding = false
      stop()
    }
    const up = (event) => event.code === 'Space' && release()
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    window.addEventListener('blur', release) // the key-up never arrives if you switch window
    return () => {
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
      window.removeEventListener('blur', release)
    }
  }, [canTalk, listen, stop, hush, heard])
  const [error, setError] = useState('')

  const load = useCallback(
    () => api('/dashboard').then((d) => { setData(d); setError('') }).catch((e) => setError(e.message)),
    [],
  )
  useEffect(() => {
    api('/settings').then((d) => setSettings(d.settings)).catch((e) => setError(e.message))
    api('/briefing').then(setSummary).catch((e) => setError(e.message))
  }, [])
  useEffect(() => {
    load()
    const timer = setInterval(load, 5000)
    return () => clearInterval(timer)
  }, [load])

  const run = (id) => api(`/searches/${id}/run`, 'POST').then(load).catch((e) => setError(e.message))
  const busy = data?.searches.some((s) => s.running)
  const state = voice.listening ? 'listening' : thinking ? 'thinking' : voice.speaking ? 'speaking' : 'idle'
  const talk = () => (voice.listening ? stop() : listen(heard))

  return (
    <section>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="command">
        <div>
      <div className="hero panel">
        <div className="core-column">
          {canTalk ? (
            <button className="reactor-button" onClick={talk} aria-pressed={voice.listening} aria-label={voice.listening ? 'Stop listening' : 'Talk to JARVIS'}>
              <Reactor state={state} busy={busy} />
            </button>
          ) : <Reactor state={state} busy={busy} />}
          {canTalk && <p className="muted" role="status">{STATE_TEXT[state]}</p>}
        </div>
        <div>
          <h2>{greeting(settings?.name)}</h2>
          <p role="status">{!data ? 'Starting up…' : busy ? 'Searching the job sites now.' : briefing(data)}</p>
          {data && !data.has_profile && <p><a href="#/profile">Upload your CV</a> so I can rank jobs by fit.</p>}
        </div>
      </div>
      <Assistant onBusy={setThinking} onChange={load} voice={voice} sendRef={send} onReady={setCanTalk} />
        </div>
        <div className="side">
          {data && (
          <ul className="stats">
            <li><a className="panel" href="#/jobs"><strong>{data.new_today}</strong> new today</a></li>
            {STAGES.map((stage) => (
              <li key={stage}><a className="panel" href="#/tracker"><strong>{data.counts[stage]}</strong> {stage}</a></li>
            ))}
          </ul>
          )}
      {summary && (
        <details className="panel summary">
          <summary>{summary.scheduled ? 'This morning’s summary' : 'Summary so far today'}</summary>
          <p className="lines">{summary.text}</p>
          {summary.delivery && <p className="muted">{summary.delivery}</p>}
          <p className="actions">
            <button onClick={() => voice.speak(summary.text, { even: true })}>Read it to me</button>
            {voice.speaking && <button onClick={voice.hush}>Stop</button>}
          </p>
        </details>
      )}
          {data && (
            <>
              <h2>{data.new_today ? 'Best new matches' : 'Waiting for a look'}</h2>
              {data.top.length === 0 && <p className="muted">Nothing here yet.</p>}
              <ul className="cards">
                {data.top.map((job) => (
                  <li key={job.id} className="row">
                    <div>
                      <button className="title" onClick={() => setOpen(job)}>{job.title}</button>
                      <p className="muted">{[job.company, job.location].filter(Boolean).join(' · ')}</p>
                    </div>
                    <Fit score={job.score} />
                  </li>
                ))}
              </ul>
              <h2>Searches</h2>
              {data.searches.length === 0 && <p><a href="#/searches">Create your first search</a></p>}
              <ul className="cards">
                {data.searches.map((s) => (
                  <li key={s.id} className="row">
                    <div>
                      <a href={`#/jobs?search=${s.id}`}>{s.name}</a>
                      <p className="muted">
                        {s.running ? 'Running…' : s.last_run ? `Last run added ${s.last_run.added} new` : 'Not run yet'}
                      </p>
                      {!s.running && s.last_run?.messages.length > 0 && <p className="warning"><a href="#/searches">{s.last_run.messages.length} {s.last_run.messages.length === 1 ? 'warning' : 'warnings'}</a></p>}
                    </div>
                    <button disabled={s.running} onClick={() => run(s.id)} aria-label={`Run ${s.name} now`}>Run</button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>
      {open && <JobDrawer job={open} onClose={() => setOpen(null)} />}
    </section>
  )
}
