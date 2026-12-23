import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/schibsted-grotesk'
import { Lens } from './Lens'
import { Workspace, reports, type Template } from './Workspace'
import './styles.css'
import './challenge.css'

const themes = ['Aurora', 'Sunset', 'Ocean', 'Candy', 'Midnight', 'Forest']
function Palette() {
  const [theme, set] = useState(() => {
    try {
      const saved = localStorage.getItem('neurodb.theme')
      if (saved && themes.includes(saved)) return saved
    } catch {}
    return themes[0]
  })
  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])
  useEffect(() => {
    const observer = new IntersectionObserver(
      ([entry]) => {
        document.documentElement.classList.toggle('reading', entry.isIntersecting)
      },
      { rootMargin: '0px 0px -10px' },
    )

    observer.observe(document.getElementById('reports')!)
    return () => observer.disconnect()
  }, [])
  return (
    <div className="palette glass" role="radiogroup" aria-label="Colour theme">
      {themes.map((name) => (
        <label key={name} title={name}>
          <input
            type="radio"
            name="theme"
            aria-label={name}
            checked={name === theme}
            onChange={() => {
              set(name)
              try {
                localStorage.setItem('neurodb.theme', name)
              } catch {}
            }}
          />
          <span />
        </label>
      ))}
    </div>
  )
}

function App() {
  const [template, select] = useState<Template>('Q1')
  const [sql, preview] = useState(false)
  const [active, activate] = useState(false)
  const [playing, play] = useState(false)
  function open(query = template, challenge = false) {
    play(challenge)
    activate(true)
    select(query)
    preview(false)
    const node = document.getElementById('reports')!
    node.focus({ preventScroll: true })
    node.scrollIntoView()
  }
  return (
    <>
      <div className="scene" aria-hidden="true">
        <div className="light" />
        {['data', 'query', 'join', 'flow', 'rows', 'total', 'links', 'sum'].map((w) => (
          <i key={w}>{w}</i>
        ))}
        <div className="ring" />
        <div className="square" />
      </div>
      <header className="glass">
        <a href="#home" className="brand">
          <svg viewBox="0 0 32 32" width="29" aria-hidden="true">
            <defs>
              <linearGradient id="logo" x2="1" y2=".8">
                <stop stopColor="var(--accent)" />
                <stop offset=".55" stopColor="var(--pink)" />
                <stop offset="1" stopColor="var(--gold)" />
              </linearGradient>
            </defs>
            <g fill="url(#logo)">
              <path d="M2 20q14 10 28 0v4c0 9-28 9-28 0z" />
              <path d="M2 12q14 10 28 0v4c0 9-28 9-28 0z" />
              <ellipse cx="16" cy="7" rx="14" ry="6" />
            </g>
            <ellipse cx="16" cy="7" rx="7" ry="2.6" fill="#fff9" />
          </svg>
          NeuroDB
        </a>
        <nav aria-label="Reports">
          {reports.map((r) => (
            <button key={r.id} onClick={() => open(r.id)}>
              {r.title}
            </button>
          ))}
        </nav>
        <button className="ink" onClick={() => open()}>
          Open report
        </button>
      </header>
      <main>
        <section id="home" aria-labelledby="question">
          <div className="intro">
            <div className="badge glass">
              <b />
              Payment reports · PostgreSQL
            </div>
            <h1 id="question">
              Can you <em>trust</em>
              <br />
              this total?
            </h1>
            <p>
              A missing payment link can change a city’s revenue.
              <br className="wide" /> Which receipt would tell you the most?
            </p>
            <div className="actions">
              <button className="ink" onClick={() => open('Q1', true)}>
                Try the challenge
              </button>
              <button className="glass" onClick={() => open()}>
                Open report
              </button>
            </div>
            <button className="scroll micro" onClick={() => open()}>
              Explore reports ↓
            </button>
          </div>
          <Lens />
        </section>
        <Workspace {...{ template, select, sql, preview, active, activate, playing, play }} />
      </main>
      <footer>
        <Palette />
      </footer>
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
import './analysis.css'
