import { StrictMode, useState } from 'react'
import { createRoot } from 'react-dom/client'
import Companies from './Companies.jsx'
import Freelance from './Freelance.jsx'
import Jobs from './Jobs.jsx'
import Profile from './Profile.jsx'
import Searches from './Searches.jsx'
import Tracker from './Tracker.jsx'
import './styles.css'

function App() {
  const [page, setPage] = useState('jobs')
  const [searchId, setSearchId] = useState('')
  const [newTerm, setNewTerm] = useState('')
  const searchFor = (title) => {
    setNewTerm(title)
    setPage('searches')
  }
  const showJobs = (id) => {
    setSearchId(String(id))
    setPage('jobs')
  }
  return (
    <>
      <header>
        <h1>Job Portal</h1>
        <nav>
          {['jobs', 'tracker', 'searches', 'companies', 'freelance', 'profile'].map((name) => (
            <button key={name} aria-current={page === name ? 'page' : undefined} onClick={() => { setNewTerm(''); setPage(name) }}>
              {name[0].toUpperCase() + name.slice(1)}
            </button>
          ))}
        </nav>
      </header>
      <main>
        {page === 'jobs' && <Jobs searchId={searchId} setSearchId={setSearchId} />}
        {page === 'tracker' && <Tracker />}
        {page === 'searches' && <Searches showJobs={showJobs} newTerm={newTerm} />}
        {page === 'companies' && <Companies />}
        {page === 'freelance' && <Freelance />}
        {page === 'profile' && <Profile searchFor={searchFor} />}
      </main>
    </>
  )
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
