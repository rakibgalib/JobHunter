import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import ClaudeSignIn from './ClaudeSignIn.jsx'
import ModelPicker from './ModelPicker.jsx'
import VoicePicker from './VoicePicker.jsx'
import { PinSettings } from './Lock.jsx'

const KEYS = [
  ['GEMINI_API_KEY', 'Gemini API key (Google AI Studio)'],
  ['OPENROUTER_API_KEY', 'OpenRouter API key'],
  ['TELEGRAM_BOT_TOKEN', 'Telegram bot token'],
  ['TELEGRAM_CHAT_ID', 'Telegram chat id'],
  // one key per Jooble country site; saving replaces the whole list
  ['JOOBLE_KEYS', 'Jooble keys, one per country, such as my:KEY, sg:KEY'],
  ['GOOGLE_CLIENT_ID', 'Google client id (for Gmail)'],
  ['GOOGLE_CLIENT_SECRET', 'Google client secret (for Gmail)'],
]

export default function Settings() {
  const [form, setForm] = useState(null)
  const [keys, setKeys] = useState({})
  const [typed, setTyped] = useState({})
  const [memories, setMemories] = useState([])
  const [fact, setFact] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const loadMemories = useCallback(() => api('/memories').then(setMemories), [])
  useEffect(() => {
    api('/settings').then((d) => { setForm(d.settings); setKeys(d.keys) }).catch((e) => setError(e.message))
    loadMemories().catch((e) => setError(e.message))
  }, [loadMemories])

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
    act(async () => {
      await api('/settings', 'PUT', form)
      await api('/assistant', 'DELETE') // the next conversation starts with the new details
    }, 'Settings saved.')
  }

  const saveKeys = (event) => {
    event.preventDefault()
    const changes = Object.fromEntries(Object.entries(typed).filter(([, v]) => v.trim()))
    act(async () => {
      setKeys(await api('/keys', 'PUT', changes))
      setTyped({})
    }, 'Keys saved.')
  }

  const removeKey = (name, label) => {
    if (window.confirm(`Remove the ${label}?`)) act(async () => setKeys(await api('/keys', 'PUT', { [name]: '' })), `${label} removed.`)
  }

  const addMemory = (event) => {
    event.preventDefault()
    act(async () => {
      await api('/memories', 'POST', { text: fact })
      setFact('')
      await loadMemories()
      await api('/assistant', 'DELETE')
    }, 'Remembered.')
  }

  const forget = (item) =>
    act(async () => {
      await api(`/memories/${item.id}`, 'DELETE')
      await loadMemories()
      await api('/assistant', 'DELETE') // so it is gone from the current conversation too
    }, 'Forgotten.')

  const input = (name, label, props = {}) => (
    <label>
      {label}
      <input value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} {...props} />
    </label>
  )
  const check = (name, label, props = {}) => (
    <label className="check">
      <input type="checkbox" checked={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.checked })} {...props} /> {label}
    </label>
  )

  return (
    <section>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!form && !error && <p>Loading…</p>}

      {form && (
        <form className="panel" onSubmit={save}>
          <h2>About you</h2>
          <div className="grid">
            {input('name', 'What should I call you?', { maxLength: 60, autoComplete: 'nickname' })}
            {input('home_country', 'Home country', { maxLength: 60 })}
            {input('target_countries', 'Target countries', { maxLength: 300 })}
            {input('target_roles', 'Target roles', { maxLength: 300 })}
            <label>
              Language I listen and speak in
              <select value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
                <option value="en-US">English (US)</option>
                <option value="en-GB">English (UK)</option>
                <option value="bn-BD">Bangla</option>
              </select>
            </label>
          </div>
          <div className="actions">{check('include_parttime', 'Include part-time jobs')}</div>
          <p className="muted">When this is off, every search leaves out jobs that are only part-time, unless that search ticks Part-time itself.</p>
          <h2>Morning summary</h2>
          <div className="actions">
            {check('briefing_on', 'Prepare a daily summary')}
            <label className="check">at <input type="time" required value={form.briefing_time} onChange={(e) => setForm({ ...form, briefing_time: e.target.value })} /></label>
            {check('briefing_telegram', 'Also send it to Telegram', { disabled: !form.briefing_telegram && !(keys.TELEGRAM_BOT_TOKEN && keys.TELEGRAM_CHAT_ID) })}
          </div>
          <p className="muted">The portal must be running. If this computer was off at that time, the summary is made when the portal next starts.</p>
          <h2>Sending</h2>
          <div className="actions">{check('outgoing_paused', 'Pause everything outgoing')}</div>
          <p className="muted">When this is on, nothing is sent, even a reply you approve. Approved items stay waiting until you switch it off.</p>
          <p><button type="submit" className="primary">Save settings</button></p>
        </form>
      )}

      <form className="panel" onSubmit={saveKeys}>
        <h2>Keys</h2>
        <p className="muted">Stored as plain text in backend\.env on this computer, and never shown again.</p>
        <div className="grid">
          {KEYS.map(([name, label]) => (
            <div key={name}>
              <label>
                {label} ({keys[name] ? 'saved' : 'not set'})
                <input type="password" autoComplete="off" placeholder={keys[name] ? 'Type to replace' : ''} value={typed[name] ?? ''} onChange={(e) => setTyped({ ...typed, [name]: e.target.value })} />
              </label>
              {keys[name] && <button type="button" onClick={() => removeKey(name, label)}>Remove<span className="sr-only"> {label}</span></button>}
            </div>
          ))}
        </div>
        <p><button type="submit" className="primary" disabled={!Object.values(typed).some((v) => v.trim())}>Save keys</button></p>
      </form>

      <ClaudeSignIn />

      <ModelPicker keys={keys} />

      <VoicePicker />
      <PinSettings />

      <h2>What I remember</h2>
      {memories.length === 0 && <p className="muted">Nothing yet. Tell me a preference, such as “no on-site jobs”, or add one here.</p>}
      <ul className="cards">
        {memories.map((item) => (
          <li key={item.id} className="row">
            <div>{item.text}</div>
            <button onClick={() => forget(item)}>Forget<span className="sr-only">: {item.text}</span></button>
          </li>
        ))}
      </ul>
      <form className="plain ask" onSubmit={addMemory}>
        <input aria-label="Something to remember" placeholder="Something to remember" required maxLength={300} value={fact} onChange={(e) => setFact(e.target.value)} />
        <button type="submit">Remember</button>
      </form>
    </section>
  )
}
