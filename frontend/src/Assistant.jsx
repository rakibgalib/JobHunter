import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import { Fit, JobDrawer } from './ui.jsx'

const EXAMPLES = ['What’s new since yesterday?', 'Find remote part-time or freelance Python work posted this week', 'Which saved jobs mention visa support?']

export default function Assistant({ onBusy, onChange, voice, sendRef, onReady }) {
  const [info, setInfo] = useState(null)
  const [log, setLog] = useState([])
  const [held, setHeld] = useState([])
  const [answers, setAnswers] = useState({})
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(null)
  const talk = useRef(null)

  const loadHeld = useCallback(() => api('/approvals').then(setHeld).catch((e) => setError(e.message)), [])
  useEffect(() => {
    api('/assistant').then((d) => { setInfo(d); setLog(d.log) }).catch((e) => setError(e.message))
    loadHeld()
  }, [loadHeld])
  useEffect(() => {
    talk.current?.scrollTo(0, talk.current.scrollHeight)
  }, [log, busy])

  const ready = Boolean(info?.available) && voice.supported
  useEffect(() => {
    onReady(ready)
  }, [ready, onReady])

  const send = async (message) => {
    if (busy) {
      setText(message) // do not lose what was said while the last request is running
      voice.finish()
      return
    }
    voice.hush()
    setBusy(true)
    onBusy(true)
    setError('')
    setLog((l) => [...l, { role: 'user', text: message }])
    try {
      const turn = await api('/assistant', 'POST', { text: message })
      setLog((l) => [...l, { role: 'assistant', ...turn }])
      setText('')
      // when nothing is read out, the conversation goes straight on to listening
      if (!voice.speak([turn.reply, turn.error].filter(Boolean).join(' '))) voice.resume()
      if (turn.apply_to) {
        const job = await api(`/jobs/${turn.apply_to}`)
        setOpen({ ...job, score: null, applyNow: true })
      }
      if (turn.page && turn.page !== 'command') window.location.hash = `/${turn.page}`
    } catch (e) {
      setError(e.message)
      voice.finish()
    } finally {
      setBusy(false)
      onBusy(false)
      loadHeld()
      onChange()
    }
  }

  // the reactor and the Space key send through here
  useEffect(() => {
    sendRef.current = send
  })

  const submit = (event) => {
    event.preventDefault()
    if (text.trim() && !busy) send(text.trim())
  }

  const decide = async (item, decision) => {
    const answer = (answers[item.id] ?? '').trim()
    setError('')
    try {
      const body = item.kind === 'send_email' ? (answers[item.id] ?? item.data.body) : undefined
      await api(`/approvals/${item.id}`, 'POST', { decision, answer: item.kind === 'send_email' ? '' : answer, body })
      await loadHeld()
      onChange()
      if (item.kind === 'question' && decision === 'approve' && info?.available) send(`My answer to your question “${item.text}”: ${answer}`)
    } catch (e) {
      setError(e.message)
    }
  }

  const clear = () => api('/assistant', 'DELETE').then(() => setLog([])).catch((e) => setError(e.message))

  return (
    <>
      {held.length > 0 && (
        <div className="panel approvals">
          <h2>Waiting for you ({held.length})</h2>
          <ul className="cards">
            {held.map((item) => (
              <li key={item.id}>
                <p>{item.text}</p>
                <form className="plain actions" onSubmit={(e) => { e.preventDefault(); decide(item, 'approve') }}>
                  {item.kind === 'send_email' && (
                    <label className="grow">
                      Reply to {item.data.to}, edit it before sending
                      <textarea rows={8} required maxLength={20000} value={answers[item.id] ?? item.data.body} onChange={(e) => setAnswers({ ...answers, [item.id]: e.target.value })} />
                    </label>
                  )}
                  {item.kind === 'question' && (
                    <input aria-label={`Answer to: ${item.text}`} required value={answers[item.id] ?? ''} onChange={(e) => setAnswers({ ...answers, [item.id]: e.target.value })} />
                  )}
                  <button type="submit" className="primary" disabled={busy}>{{ question: 'Send answer', send_email: 'Send email' }[item.kind] ?? 'Approve'}</button>
                  <button type="button" disabled={busy} onClick={() => decide(item, 'reject')}>{item.kind === 'question' ? 'Dismiss' : 'Reject'}</button>
                </form>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="panel assistant">
        <div className="row">
          <h2>Talk to F.R.I.D.A.Y.</h2>
          {log.length > 0 && <button onClick={clear} disabled={busy}>New conversation</button>}
        </div>

        {info && !info.available && (
          <p className="warning">The assistant is off. Add an API key and choose a model on the <a href="#/settings">Settings page</a>.</p>
        )}

        <div className="talk" ref={talk} role="log" aria-label="Conversation" tabIndex={0}>
          {log.length === 0 && !busy && (
            <div className="empty">
              <p className="muted">{info?.available ? 'Try one of these, or ask your own.' : 'Our conversation will appear here.'}</p>
              {info?.available && EXAMPLES.map((example) => <button key={example} onClick={() => send(example)}>{example}</button>)}
            </div>
          )}
            {log.map((entry, i) => (
              <div key={i} className={`bubble ${entry.role}`}>
                <span className="sr-only">{entry.role === 'user' ? 'You: ' : 'F.R.I.D.A.Y.: '}</span>
                {entry.role === 'user' ? <p>{entry.text}</p> : (
                  <>
                    {entry.reply && <p>{entry.reply}</p>}
                    {entry.error && <p className="error">{entry.error}</p>}
                    {entry.done.map((line, n) => <p key={n} className="muted">✓ {line}</p>)}
                    {entry.jobs.length > 0 && (
                      <ol>
                        {entry.jobs.map((job) => (
                          <li key={job.id}>
                            <button className="title" onClick={() => setOpen(job)}>{job.title}</button>{' '}
                            <span className="muted">{job.company}</span> <Fit score={job.score} />
                          </li>
                        ))}
                      </ol>
                    )}
                  </>
                )}
              </div>
            ))}
            {busy && <p className="muted">Working…</p>}
        </div>

        {voice.heard && <p className="muted">Heard: {voice.heard}</p>}
        {voice.problem && <p className="warning" role="alert">{voice.problem}</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <form className="plain ask" onSubmit={submit}>
          <input aria-label="Message to F.R.I.D.A.Y." placeholder="Ask or tell me something" maxLength={4000} value={text} disabled={!info?.available} onChange={(e) => setText(e.target.value)} />
          <button type="submit" className="primary" disabled={busy || !info?.available || !text.trim()}>Send</button>
        </form>
        {info?.available && !voice.supported && <p className="muted">Voice needs Edge or Chrome. Typing works here.</p>}
        {ready && (
          <div className="actions">
            <label className="check"><input type="checkbox" checked={!voice.muted} onChange={voice.toggleMuted} /> Speak replies</label>
            {voice.speaking && <button onClick={voice.hush}>Stop speaking</button>}
          </div>
        )}
        {info?.available && (
          <p className="muted">
            Messages and the details needed to answer go to the AI model {info.model}. Its provider may bill you.
            {ready && ' While you talk, the browser sends the audio to its maker’s speech service.'}
          </p>
        )}
      </div>
      {open && <JobDrawer key={open.id} job={open} applyNow={open.applyNow} onClose={() => setOpen(null)} />}
    </>
  )
}
