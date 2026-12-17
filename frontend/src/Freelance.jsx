import { useEffect, useState } from 'react'
import { api } from './api.js'
import Leads from './Leads.jsx'

// Links only: these sites restrict collecting their listings, so the portal never fetches them.
const SITES = [
  ['Freelancer.com', (q) => `https://www.freelancer.com/search/projects?q=${q}`],
  ['Upwork', (q) => `https://www.upwork.com/nx/search/jobs/?q=${q}`],
]

export default function Freelance() {
  const [skills, setSkills] = useState(null)
  const [typed, setTyped] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    api('/profile')
      .then((data) => setSkills(data.profile?.skills ?? []))
      .catch((e) => setError(e.message))
  }, [])

  const wanted = typed.trim() ? [typed.trim()] : (skills ?? [])

  return (
    <section>
      <p>Each link opens that site’s own search in a new tab. Projects are not collected or scored here.</p>
      <form className="plain toolbar" role="search" onSubmit={(e) => e.preventDefault()}>
        <input type="search" aria-label="Skill to search for" placeholder="Search another skill" value={typed} onChange={(e) => setTyped(e.target.value)} />
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {!error && skills === null && <p>Loading…</p>}
      {skills !== null && wanted.length === 0 && <p>Upload your CV on the Profile page to list your skills here, or type a skill above.</p>}
      <ul className="cards">
        {wanted.map((skill) => (
          <li key={skill}>
            <div className="row">
              <div><strong>{skill}</strong></div>
              <div className="actions">
                {SITES.map(([name, url]) => (
                  <a key={name} href={url(encodeURIComponent(skill))} target="_blank" rel="noreferrer">
                    {name}<span className="sr-only">: {skill} projects (new tab)</span>
                  </a>
                ))}
              </div>
            </div>
          </li>
        ))}
      </ul>
      <Leads />
    </section>
  )
}
