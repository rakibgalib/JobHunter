import { useCallback, useEffect, useRef, useState } from 'react'

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition
const synth = window.speechSynthesis

const PROBLEMS = {
  'not-allowed': 'The microphone is blocked. Allow it from the icon in the address bar.',
  'service-not-allowed': 'This browser does not allow speech recognition. Try Edge or Chrome.',
  'audio-capture': 'No microphone was found.',
  network: 'Speech recognition could not reach its service. Check your internet connection.',
}

function read(key, fallback = '') {
  try {
    return localStorage.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}

function write(key, value) {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* the choice just will not be remembered */
  }
}

/** The chosen voice (by its id) and speed, kept in this browser. */
export const voiceChoice = {
  get: () => ({ uri: read('friday-voice'), rate: Number(read('friday-rate', '1')) || 1 }),
  set: (uri, rate) => {
    write('friday-voice', uri)
    write('friday-rate', String(rate))
  },
}

/** Installed voices; the browser fills the list in a moment after the page opens. */
export function useVoices() {
  const [voices, setVoices] = useState(() => synth?.getVoices() ?? [])
  useEffect(() => {
    if (!synth) return undefined
    const update = () => setVoices(synth.getVoices())
    update()
    synth.addEventListener('voiceschanged', update)
    return () => synth.removeEventListener('voiceschanged', update)
  }, [])
  return voices
}

export function say(text, language = 'en-US') {
  if (!synth || !text) return false
  synth.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  const { uri, rate } = voiceChoice.get()
  const voices = synth.getVoices()
  // the chosen voice, else a British English one where installed
  const wanted = language.startsWith('en') ? 'en-GB' : language
  const voice = voices.find((v) => v.voiceURI === uri) ?? voices.find((v) => v.lang === wanted)
  if (voice) utterance.voice = voice
  utterance.lang = voice?.lang ?? language
  utterance.rate = rate
  synth.speak(utterance)
  return utterance
}

/**
 * Talking and spoken replies. One press starts a conversation: it listens, passes what you said on,
 * waits for the reply to be read out, then listens again. It ends when you press again, press Esc,
 * or say nothing. The microphone is closed whenever the conversation is over or a reply is read.
 */
export function useVoice(language = 'en-US') {
  const [listening, setListening] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [conversing, setConversing] = useState(false)
  const [heard, setHeard] = useState('')
  const [problem, setProblem] = useState('')
  const [muted, setMuted] = useState(() => (read('friday-muted', read('jarvis-muted')) === '1'))
  const active = useRef(null)
  const mutedNow = useRef(muted)
  const talking = useRef(null) // the function that receives what you said, while a conversation lasts
  const again = useRef(() => {})

  const hush = useCallback(() => {
    synth?.cancel()
    setSpeaking(false)
  }, [])

  const finish = useCallback(() => {
    talking.current = null
    setConversing(false)
    active.current?.stop()
  }, [])

  const listen = useCallback(() => {
    if (!Recognition || active.current || !talking.current) return
    hush() // talking over F.R.I.D.A.Y. interrupts it
    const recognition = new Recognition()
    recognition.lang = language
    recognition.interimResults = true
    recognition.continuous = false // the browser ends it after you pause; silence ends the conversation
    let text = ''
    recognition.onresult = (event) => {
      text = Array.from(event.results, (r) => r[0].transcript).join(' ').trim()
      setHeard(text)
    }
    recognition.onerror = (event) => {
      if (event.error !== 'aborted' && event.error !== 'no-speech') setProblem(PROBLEMS[event.error] ?? `Speech recognition failed (${event.error}).`)
    }
    recognition.onend = () => {
      active.current = null
      setListening(false)
      setHeard('')
      const receive = talking.current
      if (!text || !receive) {
        finish() // nothing was said: the conversation is over
        return
      }
      receive(text) // the reply arrives later and calls resume()
    }
    active.current = recognition
    setProblem('')
    setListening(true)
    try {
      recognition.start()
    } catch {
      active.current = null
      setListening(false)
      finish()
      setProblem('The microphone could not be started.')
    }
  }, [finish, hush, language])

  again.current = listen

  /** Start a conversation. `onText` gets each thing you say. */
  const converse = useCallback((onText) => {
    if (talking.current) return
    talking.current = onText
    setConversing(true)
    listen()
  }, [listen])

  /** Called when a reply is done (and read out, if it is read), to listen for the next thing. */
  const resume = useCallback(() => {
    if (talking.current) again.current()
  }, [])

  const speak = useCallback((text, { even = false } = {}) => {
    // `even` is for a button that asks to be read to, whatever the mute setting
    if (!synth || !text || (mutedNow.current && !even) || active.current) return false
    const utterance = say(text, language)
    if (!utterance) return false
    utterance.onstart = () => setSpeaking(true)
    utterance.onend = utterance.onerror = () => {
      setSpeaking(false)
      resume()
    }
    return true
  }, [language, resume])

  const toggleMuted = useCallback(() => {
    const next = !mutedNow.current
    mutedNow.current = next
    setMuted(next)
    if (next) hush()
    write('friday-muted', next ? '1' : '0')
  }, [hush])

  // leaving the page closes the microphone and stops talking, without sending anything
  useEffect(() => () => {
    talking.current = null
    if (active.current) {
      active.current.onend = null
      active.current.abort()
      active.current = null
    }
    synth?.cancel()
  }, [])

  return {
    supported: Boolean(Recognition), listening, speaking, conversing, heard, problem, muted,
    converse, finish, resume, speak, hush, toggleMuted,
  }
}
