import { useState } from 'react'
import { api } from './api.js'

// WhatsApp has no official way to read or send from a personal account, so you paste and send yourself.
export default function WhatsApp() {
  const [message, setMessage] = useState('')
  const [instructions, setInstructions] = useState('')
  const [number, setNumber] = useState('')
  const [reply, setReply] = useState('')
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')

  const draft = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    setCopied(false)
    try {
      setReply((await api('/mail/chat-draft', 'POST', { message, instructions })).reply)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const copy = () => navigator.clipboard.writeText(reply).then(() => setCopied(true), () => setError('Could not copy. Select the text and copy it yourself.'))

  const digits = number.replace(/\D/g, '')
  const gap = reply.includes('[fill in:')
  const link = `https://wa.me/${digits}?text=${encodeURIComponent(reply)}`

  return (
    <div className="panel box">
      <h2>WhatsApp reply</h2>
      <p className="muted">Paste a message from WhatsApp and F.R.I.D.A.Y. drafts a reply. You send it yourself: nothing is read from or sent to WhatsApp by the portal.</p>
      <form className="plain actions" onSubmit={draft}>
        <label className="grow">
          Their message
          <textarea rows={4} required maxLength={6000} value={message} onChange={(e) => setMessage(e.target.value)} />
        </label>
        <label className="grow">
          What should the reply say? (optional)
          <input maxLength={1000} value={instructions} placeholder="e.g. yes, I can start Monday" onChange={(e) => setInstructions(e.target.value)} />
        </label>
        <button type="submit" className="primary" disabled={busy || !message.trim()}>{busy ? 'Drafting…' : 'Draft a reply'}</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {reply && (
        <div className="actions">
          <label className="grow">
            Reply, edit it before sending
            <textarea rows={5} value={reply} onChange={(e) => { setReply(e.target.value); setCopied(false) }} />
          </label>
          <label className="grow">
            Their number with country code (optional)
            <input inputMode="tel" placeholder="e.g. +880 1712 345678" value={number} onChange={(e) => setNumber(e.target.value)} />
          </label>
          {gap && <p className="warning" role="alert">Fill in the [fill in: …] gap before sending.</p>}
          {!gap && reply.trim() && (
            <a className="button primary" href={link} target="_blank" rel="noreferrer">
              Open in WhatsApp<span className="sr-only"> (new tab)</span>
            </a>
          )}
          <button type="button" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
        </div>
      )}
    </div>
  )
}
