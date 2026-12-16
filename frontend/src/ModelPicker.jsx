import { useEffect, useState } from 'react'
import { api } from './api.js'

const label = (m) => `${m.name}${m.free && !m.name.includes('(free)') ? ' (free)' : ''}${m.tools === false ? ' (no tools)' : ''}`

export default function ModelPicker({ keys }) {
  const [list, setList] = useState(null)
  const [choice, setChoice] = useState('')
  const [filter, setFilter] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api('/models').then((d) => { setList(d); setChoice(d.current) }).catch((e) => setError(e.message))
  }, [keys.OPENROUTER_API_KEY, keys.GEMINI_API_KEY])

  const save = async (event) => {
    event.preventDefault()
    setError('')
    setMessage('')
    try {
      const { current } = await api('/model', 'PUT', { model: choice })
      setList({ ...list, current })
      setMessage(`Now using ${current}.`)
    } catch (e) {
      setError(e.message)
    }
  }

  const words = filter.toLowerCase().split(/\s+/).filter(Boolean)
  // the chosen model stays listed whatever the filter says
  const shown = (models) => models.filter((m) => m.id === choice || words.every((w) => `${label(m)} ${m.id}`.toLowerCase().includes(w)))
  const google = list?.gemini ?? [] // missing while a server from before Gemini is still running
  const known = list && [...list.direct, ...google, ...list.openrouter]
  const chosen = known?.find((m) => m.id === choice)
  const viaRouter = choice.includes('/')
  const viaGoogle = !viaRouter && choice.startsWith('gemini')

  return (
    <form className="panel" onSubmit={save}>
      <h2>AI model</h2>
      {!list && !error && <p role="status">Loading models…</p>}
      {list && (
        <>
          {list.problem && <p className="warning" role="alert">{list.problem}</p>}
          <div className="grid">
            <label>
              Filter the list
              <input type="search" placeholder="e.g. free, gemini, llama" value={filter} onChange={(e) => setFilter(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && e.preventDefault()} />
            </label>
            <label>
              Model
              <select value={choice} onChange={(e) => setChoice(e.target.value)}>
                {!chosen && <option value={choice}>{choice}</option>}
                <optgroup label="Claude, with your Claude Code sign-in">
                  {shown(list.direct).map((m) => <option key={m.id} value={m.id}>{label(m)}</option>)}
                </optgroup>
                <optgroup label={`Gemini, with your Google key (${shown(google).length})`}>
                  {shown(google).map((m) => <option key={m.id} value={m.id}>{label(m)}</option>)}
                </optgroup>
                <optgroup label={`OpenRouter (${shown(list.openrouter).length})`}>
                  {shown(list.openrouter).map((m) => <option key={m.id} value={m.id}>{label(m)}</option>)}
                </optgroup>
              </select>
            </label>
          </div>
          {chosen?.tools === false && <p className="warning">This model cannot use tools, so F.R.I.D.A.Y. cannot search or change anything with it.</p>}
          {!keys.GEMINI_API_KEY && <p className="muted">Save your Gemini API key above to list Google’s models here.</p>}
          {viaGoogle && !keys.GEMINI_API_KEY && <p className="warning">Save your Gemini API key above before using this model.</p>}
          {viaGoogle && <p className="muted">What you send goes to Google. On the free tier Google may use it to improve its products.</p>}
          {viaRouter && !keys.OPENROUTER_API_KEY && <p className="warning">Save your OpenRouter API key above before using this model.</p>}
          {viaRouter && <p className="muted">What you send goes to OpenRouter and the model’s maker. Some free models may keep it or train on it.</p>}
          <p><button type="submit" className="primary" disabled={choice === list.current}>Use this model</button></p>
        </>
      )}
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  )
}
