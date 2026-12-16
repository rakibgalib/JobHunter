import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import { Tags } from './ui.jsx'
import WhatsApp from './WhatsApp.jsx'

const CATEGORIES = { interview: 'Interview', recruiter: 'Recruiter', client: 'Client', other: 'Other', unsorted: 'Not sorted' }
const CONNECTED = {
  ok: 'Gmail is connected. Checking your mail…',
  cancelled: 'Gmail was not connected: the sign-in was cancelled.',
  expired: 'That sign-in had expired. Press Connect Gmail again.',
  failed: 'Gmail could not be connected. Check the client id and secret on the Settings page, then try again.',
}
const when = (value) => value && new Date(`${value}Z`).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })

function Setup({ redirect }) {
  return (
    <div className="panel box">
      <h2>Set up Gmail</h2>
      <p>Gmail needs a sign-in client of your own from Google Cloud. It is free and takes about ten minutes, once.</p>
      <ol className="lines">
        <li>Open console.cloud.google.com, create a project, and enable the <strong>Gmail API</strong>.</li>
        <li>In <strong>Google Auth Platform</strong>, set the app up as <strong>External</strong> and add your Gmail address as a test user.</li>
        <li>Under <strong>Clients</strong>, create a client of type <strong>Web application</strong> with this authorised redirect URI: <code>{redirect}</code></li>
        <li>Paste its client id and client secret in Keys on the <a href="#/settings">Settings page</a>, then come back here.</li>
      </ol>
      <p className="muted">While the app is in “Testing”, Google ends the sign-in after 7 days. To stay connected, press “Publish app” in Google Auth Platform. Google then shows a warning that the app is not verified when you sign in; that is expected for an app only you use.</p>
    </div>
  )
}

function Message({ email, onDone, onDrafted }) {
  const [full, setFull] = useState(null)
  const [instructions, setInstructions] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api(`/mail/${email.id}`).then(setFull).catch((e) => setError(e.message))
  }, [email.id])

  const draft = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api(`/mail/${email.id}/draft`, 'POST', { instructions })
      setInstructions('')
      onDrafted()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      {error && <p className="error" role="alert">{error}</p>}
      {!full && !error && <p>Loading…</p>}
      {full && <pre>{full.body || '(no text)'}</pre>}
      <form className="plain actions" onSubmit={draft}>
        <label className="grow">
          What should the reply say? (optional)
          <input value={instructions} maxLength={1000} placeholder="e.g. Monday works, ask about the salary range" onChange={(e) => setInstructions(e.target.value)} />
        </label>
        <button type="submit" className="primary" disabled={busy}>{busy ? 'Drafting…' : 'Draft a reply'}</button>
        <button type="button" disabled={busy} onClick={onDone}>{email.status === 'done' ? 'Mark as new' : 'Mark done'}</button>
      </form>
    </div>
  )
}

export default function Mail({ connect }) {
  const [status, setStatus] = useState(null)
  const [mail, setMail] = useState(null)
  const [sent, setSent] = useState([])
  const [category, setCategory] = useState('')
  const [showDone, setShowDone] = useState(false)
  const [open, setOpen] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(CONNECTED[connect] ?? '')
  const [error, setError] = useState('')

  const loadMail = useCallback(async () => {
    const query = new URLSearchParams()
    if (category) query.set('category', category)
    if (!showDone) query.set('status', 'new')
    const [found, log] = await Promise.all([api(`/mail?${query}`), api('/mail/sent')])
    setMail(found)
    setSent(log)
  }, [category, showDone])

  const work = async (doing, done) => {
    setBusy(true)
    setError('')
    setMessage('')
    try {
      setMessage(await doing())
      if (done) await done()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const check = () => work(async () => {
    const result = await api('/mail/sync', 'POST')
    setStatus(await api('/mail/status'))
    if (result.problems.length) setError(result.problems.join(' '))
    return result.added ? `${result.added} new email${result.added === 1 ? '' : 's'}.` : 'No new email.'
  }, loadMail)

  useEffect(() => {
    api('/mail/status')
      .then((s) => {
        setStatus(s)
        if (s.address && connect === 'ok') check()
      })
      .catch((e) => setError(e.message))
    // check once after connecting; check() changes with the filters, which must not repeat it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connect])

  useEffect(() => {
    if (status?.address) loadMail().catch((e) => setError(e.message))
  }, [status?.address, loadMail])

  const sortAll = () => work(async () => {
    const { sorted } = await api('/mail/sort', 'POST')
    return `Sorted ${sorted} email${sorted === 1 ? '' : 's'}.`
  }, loadMail)

  const disconnect = () => {
    if (!window.confirm('Disconnect Gmail? Mail already fetched stays here.')) return
    work(async () => {
      await api('/mail/disconnect', 'POST')
      setStatus(await api('/mail/status'))
      return 'Gmail is disconnected.'
    })
  }

  const toggleDone = (email) => work(async () => {
    await api(`/mail/${email.id}`, 'PATCH', { status: email.status === 'done' ? 'new' : 'done' })
    setOpen(null)
    return email.status === 'done' ? 'Marked as new.' : 'Marked done.'
  }, loadMail)

  const unsorted = mail?.some((e) => e.category === 'unsorted')

  return (
    <section>
      <h2>Gmail</h2>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!status && !error && <p>Loading…</p>}

      {status && !status.configured && !status.address && <Setup redirect={status.redirect_uri} />}

      {status?.configured && !status.address && (
        <div className="panel box">
          <h2>Connect Gmail</h2>
          <p>F.R.I.D.A.Y. reads your inbox to sort job mail and draft replies. It can send only a reply you approve, and never deletes or changes your mail.</p>
          <p><a className="button primary" href="/api/mail/connect">Connect Gmail</a></p>
        </div>
      )}

      {status?.address && (
        <>
          <div className="panel box row">
            <div>
              <strong>{status.address}</strong>
              <p className="muted">{status.synced_at ? `Last checked ${when(status.synced_at)}. Checked every 30 minutes while the portal runs.` : 'Not checked yet.'}</p>
            </div>
            <div className="actions">
              <button className="primary" onClick={check} disabled={busy}>{busy ? 'Working…' : 'Check mail now'}</button>
              {unsorted && <button onClick={sortAll} disabled={busy}>Sort the rest</button>}
              <button onClick={disconnect} disabled={busy}>Disconnect</button>
            </div>
          </div>

          <form className="plain toolbar" onSubmit={(e) => e.preventDefault()}>
            <label>
              Show
              <select value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="">All mail</option>
                {Object.entries(CATEGORIES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </label>
            <label className="check"><input type="checkbox" checked={showDone} onChange={(e) => setShowDone(e.target.checked)} /> Include done</label>
          </form>

          {mail && mail.length === 0 && <p>No email here. Mail from the last 7 days is fetched, leaving out promotions and social updates.</p>}
          <ul className="cards">
            {mail?.map((email) => (
              <li key={email.id}>
                <button className="title" aria-expanded={open === email.id} onClick={() => setOpen(open === email.id ? null : email.id)}>
                  {email.subject}
                </button>
                <Tags items={[CATEGORIES[email.category], email.sender, when(email.received_at), email.job_id && 'tracker updated', email.status === 'done' && 'done']} />
                {email.summary && <p>{email.summary}</p>}
                {open === email.id && (
                  <Message
                    email={email}
                    onDone={() => toggleDone(email)}
                    onDrafted={() => setMessage('The draft is waiting for you under “Waiting for you” on the Command page. Nothing is sent until you approve it.')}
                  />
                )}
              </li>
            ))}
          </ul>

          {sent.length > 0 && (
            <div className="panel box">
              <h2>Sent from the portal</h2>
              <ul className="cards">
                {sent.map((s) => (
                  <li key={s.id}>
                    <strong>{s.subject}</strong>
                    <Tags items={[`to ${s.to}`, when(s.sent_at)]} />
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}

      <WhatsApp />
    </section>
  )
}
