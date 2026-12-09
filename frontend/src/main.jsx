import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import Companies from './Companies.jsx'
import Dashboard from './Dashboard.jsx'
import Freelance from './Freelance.jsx'
import Jobs from './Jobs.jsx'
import Profile from './Profile.jsx'
import Searches from './Searches.jsx'
import Settings from './Settings.jsx'
import Tracker from './Tracker.jsx'
import './styles.css'

const PAGES = { command: 'Command', jobs: 'Jobs', tracker: 'Tracker', searches: 'Searches', companies: 'Companies', freelance: 'Freelance', profile: 'Profile', settings: 'Settings' }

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
    document.title = `${PAGES[page]} · JARVIS`
  }, [page])

  return (
    <>
      <header>
        <h1>J.A.R.V.I.S <span>job hunter</span></h1>
        <nav aria-label="Pages">
          {Object.entries(PAGES).map(([key, label]) => (
            <a key={key} href={`#/${key}`} aria-current={page === key ? 'page' : undefined}>{label}</a>
          ))}
        </nav>
      </header>
      <main>
        {page === 'command' && <Dashboard />}
        {page === 'jobs' && <Jobs key={params.toString()} searchId={params.get('search') ?? ''} />}
        {page === 'tracker' && <Tracker />}
        {page === 'searches' && <Searches key={params.toString()} newTerm={params.get('term') ?? ''} />}
        {page === 'companies' && <Companies />}
        {page === 'freelance' && <Freelance />}
        {page === 'profile' && <Profile />}
        {page === 'settings' && <Settings />}
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
