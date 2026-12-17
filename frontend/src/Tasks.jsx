import { useCallback, useEffect, useState } from 'react'
import { api } from './api.js'
import Review from './Review.jsx'

const when = (due) => (due ? due.replace('T', ' ') : 'no date')

export default function Tasks() {
  const [tasks, setTasks] = useState(null)
  const [title, setTitle] = useState('')
  const [due, setDue] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => api('/tasks').then(setTasks).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load])

  const run = async (action, done) => {
    setError('')
    try {
      await action()
      setMessage(done)
      await load()
    } catch (e) {
      setError(e.message)
    }
  }

  const add = (e) => {
    e.preventDefault()
    run(() => api('/tasks', 'POST', { title, due }).then(() => { setTitle(''); setDue('') }), 'Task added.')
  }

  return (
    <section>
      <form onSubmit={add} className="toolbar">
        <label>Task <input required maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Renew passport" /></label>
        <label>Due <input type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} /></label>
        <button type="submit">Add task</button>
      </form>
      <p role="status">{message}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {!tasks && !error && <p>Loading…</p>}
      {tasks?.length === 0 && <p>Nothing to do. Add a task above, or tell Friday: “remind me tomorrow at 9 to call the bank”.</p>}
      <ul className="cards">
        {tasks?.map((t) => (
          <li key={t.id}>
            <div className="row">
              <div>
                <strong>{t.title}</strong>
                <p className="muted">{t.overdue ? 'Due now or overdue · ' : ''}{when(t.due)}</p>
              </div>
              <div className="actions">
                <button type="button" onClick={() => run(() => api(`/tasks/${t.id}`, 'PATCH', { done: true }), `Finished “${t.title}”.`)}>
                  Done<span className="sr-only">: {t.title}</span>
                </button>
                <button type="button" onClick={() => run(() => api(`/tasks/${t.id}`, 'DELETE'), `Deleted “${t.title}”.`)}>
                  Delete<span className="sr-only">: {t.title}</span>
                </button>
              </div>
            </div>
          </li>
        ))}
      </ul>
      <Review />
    </section>
  )
}
