import { useState } from 'react'
import { say, voiceChoice, useVoices } from './voice.js'

// the voices come from this computer and browser, so the list differs between machines
export default function VoicePicker() {
  const voices = useVoices()
  const [uri, setUri] = useState(() => voiceChoice.get().uri)
  const [rate, setRate] = useState(() => voiceChoice.get().rate)
  const [saved, setSaved] = useState('')

  const sorted = [...voices].sort((a, b) => a.lang.localeCompare(b.lang) || a.name.localeCompare(b.name))
  const change = (nextUri, nextRate) => {
    setUri(nextUri)
    setRate(nextRate)
    voiceChoice.set(nextUri, nextRate)
    setSaved('Saved.')
  }
  const test = () => say('Hello, I am F.R.I.D.A.Y. This is how I sound.')

  if (!window.speechSynthesis) return null
  return (
    <section className="panel">
      <h2>Voice</h2>
      <div className="grid">
        <label>
          Voice that reads replies
          <select value={uri} onChange={(e) => change(e.target.value, rate)}>
            <option value="">Automatic (British English if available)</option>
            {sorted.map((v) => <option key={v.voiceURI} value={v.voiceURI}>{v.name} ({v.lang})</option>)}
          </select>
        </label>
        <label>
          Speed ({rate.toFixed(1)}×)
          <input type="range" min="0.6" max="1.6" step="0.1" value={rate} onChange={(e) => change(uri, Number(e.target.value))} />
        </label>
      </div>
      <p><button type="button" onClick={test}>Hear this voice</button></p>
      <p className="muted" role="status">{saved || 'Edge’s “Natural” voices sound best. More voices can be added in Windows under Settings, Time & language, Speech.'}</p>
    </section>
  )
}
