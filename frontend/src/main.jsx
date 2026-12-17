import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import Companies from './Companies.jsx'
import Dashboard from './Dashboard.jsx'
import Freelance from './Freelance.jsx'
import Jobs from './Jobs.jsx'
import { Gate } from './Lock.jsx'
import Mail from './Mail.jsx'
import Profile from './Profile.jsx'
import Searches from './Searches.jsx'
import Settings from './Settings.jsx'
import Tasks from './Tasks.jsx'
import Documents from './Documents.jsx'
import Money from './Money.jsx'
import Tracker from './Tracker.jsx'
import './styles.css'

const PAGES = { command: 'Command', jobs: 'Jobs', tracker: 'Tracker', searches: 'Searches', companies: 'Companies', mail: 'Messages', freelance: 'Freelance', tasks: 'Tasks', money: 'Money', documents: 'Documents', profile: 'Profile', settings: 'Settings' }

// simple line icons, drawn here so no icon library is needed
const ICONS = {
  command: 'M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18ZM12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6Z',
  jobs: 'M4 8h16v11H4ZM9 8V5h6v3M4 13h16',
  tracker: 'M4 4h4v16H4ZM10 4h4v11h-4ZM16 4h4v7h-4Z',
  searches: 'M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13ZM15.5 15.5L20 20',
  companies: 'M5 21V4h9v17M14 10h5v11M3 21h18M8 8h3M8 12h3M8 16h3',
  mail: 'M3 6h18v12H3ZM3 6l9 7l9-7',
  freelance: 'M4 5h16v11H4ZM2 19h20',
  tasks: 'M5 4h14v16H5ZM8 9l2 2l3-4M8 15h8',
  money: 'M12 3v18M16 7c-1-1.5-7-2-7 1.5c0 4 8 2 8 6c0 3.5-6.5 3-8 1',
  documents: 'M6 3h8l4 4v14H6ZM14 3v4h4M9 12h6M9 16h6',
  profile: 'M12 4a4 4 0 1 0 0 8a4 4 0 0 0 0-8ZM4 21c1-5 15-5 16 0',
  settings: 'M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4',
}

// the page lives in the address (#/jobs?search=2), so reload and Back work
const readRoute = () => {
  const [path, query] = window.location.hash.replace(/^#\/?/, '').split('?')
  return { page: PAGES[path] ? path : 'command', params: new URLSearchParams(query) }
}

function App() {
  const [route, setRoute] = useState(readRoute)
  useEffect(() => {
    const change = () => setRoute(readRoute())
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])
  const { page, params } = route
  useEffect(() => {
    document.title = `${PAGES[page]} · F.R.I.D.A.Y.`
  }, [page])

  return (
    <>
      <header>
        <h1>F.R.I.D.A.Y. <span>personal assistant</span></h1>
        <nav aria-label="Pages">
          {Object.entries(PAGES).map(([key, label]) => (
            <a key={key} href={`#/${key}`} aria-current={page === key ? 'page' : undefined}>
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[key]} /></svg>
              {label}
            </a>
          ))}
        </nav>
      </header>
      <main>
        {page !== 'command' && <h2 className="page-title">{PAGES[page]}</h2>}
        {page === 'command' && <Dashboard />}
        {page === 'jobs' && <Jobs key={params.toString()} searchId={params.get('search') ?? ''} />}
        {page === 'tracker' && <Tracker />}
        {page === 'searches' && <Searches key={params.toString()} newTerm={params.get('term') ?? ''} />}
        {page === 'companies' && <Companies />}
        {page === 'mail' && <Mail key={params.get('connect') ?? ''} connect={params.get('connect') ?? ''} />}
        {page === 'freelance' && <Freelance />}
        {page === 'tasks' && <Tasks />}
        {page === 'money' && <Money />}
        {page === 'documents' && <Documents />}
        {page === 'profile' && <Profile />}
        {page === 'settings' && <Settings />}
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Gate><App /></Gate>
  </StrictMode>,
)
