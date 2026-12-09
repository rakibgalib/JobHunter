import { useCallback, useEffect, useRef, useState } from 'react'

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
const synth = window.speechSynthesis

const PROBLEMS = {
  'not-allowed': 'The microphone is blocked. Allow it from the icon in the address bar.',
  'service-not-allowed': 'This browser does not allow speech recognition. Try Edge or Chrome.',
  'audio-capture': 'No microphone was found.',
  network: 'Speech recognition could not reach its service. Check your internet connection.',
  'no-speech': 'I did not hear anything.',
}

function readMuted() {
  try {
    return localStorage.getItem('jarvis-muted') === '1'
  } catch {
    return false
  }
}

/** Push-to-talk and spoken replies. The microphone is only open between listen() and the end of speech. */
export function useVoice(language = 'en-US') {
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [heard, setHeard] = useState('')
  const [problem, setProblem] = useState('')
  const [muted, setMuted] = useState(readMuted)
  const active = useRef(null)
  const mutedNow = useRef(muted)

  const hush = useCallback(() => {
    synth?.cancel()
    setSpeaking(false)
  }, [])

  const stop = useCallback(() => active.current?.stop(), [])

  const listen = useCallback((onText, { hold = false } = {}) => {
    if (!Recognition || active.current) return
    hush() // talking over JARVIS interrupts it
    const recognition = new Recognition()
    recognition.lang = language
    recognition.interimResults = true
    recognition.continuous = hold // a held key decides when you have finished
    let text = ''
    recognition.onresult = (event) => {
      text = Array.from(event.results, (r) => r[0].transcript).join(' ').trim()
      setHeard(text)
    }
    recognition.onerror = (event) => {
      if (event.error !== 'aborted') setProblem(PROBLEMS[event.error] ?? `Speech recognition failed (${event.error}).`)
    }
    recognition.onend = () => {
      active.current = null
      setListening(false)
      setHeard('')
      if (text) onText(text)
    }
    active.current = recognition
    setProblem('')
    setListening(true)
    try {
      recognition.start()
    } catch {
      active.current = null
      setListening(false)
      setProblem('The microphone could not be started.')
    }
  }, [hush, language])

  const speak = useCallback((text, { even = false } = {}) => {
    // `even` is for a button that asks to be read to, whatever the mute setting
    if (!synth || !text || (mutedNow.current && !even) || active.current) return
    synth.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    // JARVIS sounds British where an English voice of that kind is installed
    const wanted = language.startsWith('en') ? 'en-GB' : language
    const voice = synth.getVoices().find((v) => v.lang === wanted)
    if (voice) utterance.voice = voice
    utterance.lang = voice?.lang ?? language
    utterance.onstart = () => setSpeaking(true)
    utterance.onend = utterance.onerror = () => setSpeaking(false)
    synth.speak(utterance)
  }, [language])

  const toggleMuted = useCallback(() => {
    const next = !mutedNow.current
    mutedNow.current = next
    setMuted(next)
    if (next) hush()
    try {
      localStorage.setItem('jarvis-muted', next ? '1' : '0')
    } catch {
      /* the choice just will not be remembered */
    }
  }, [hush])

  // leaving the page closes the microphone and stops talking, without sending anything
  useEffect(() => () => {
    if (active.current) {
      active.current.onend = null
      active.current.abort()
      active.current = null
    }
    synth?.cancel()
  }, [])

  return { supported: Boolean(Recognition), listening, speaking, heard, problem, muted, listen, stop, speak, hush, toggleMuted }
}
