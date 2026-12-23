import { useEffect, useRef } from 'react'
import sources from '../../../experiments/sources.json'
import './research.css'

type Counts = Record<'train' | 'validation' | 'test', number>
type Profile = { seed: number; splits: Counts; masked: Counts }
type Report = { samples: Record<string, Profile>; fixture: number }
const published = import.meta.glob<Report>('./research.local.json', { eager: true, import: 'default' })[
  './research.local.json'
]
const fmt = new Intl.NumberFormat('en-US')
const total = (counts: Counts) => counts.train + counts.validation + counts.test
const datasets = [
  ['olist', 'Olist', 'Order payments · BRL'],
  ['rel-f1', 'Stanford RelBench', 'Formula 1 results · constructor links'],
  ['salt', 'SAP SALT', 'Enterprise sales documents · access required'],
] as const

export function Research({ back }: { back: () => void }) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    document.getElementById('reports')?.scrollIntoView()
  }, [])
  return (
    <div className="desk research">
      <div className="micro">Research · Offline experiments</div>
      <h2 ref={heading} tabIndex={-1}>
        Dataset sources
      </h2>
      <p>Sample sizes count usable rows after cleaning. Masked links are simulated errors.</p>
      <section className="reviewSheet">
        {datasets.map(([key, title, description]) => {
          const info = sources[key]
          const sample = published?.samples[key]
          return (
            <div className="source" key={key}>
              <div>
                <h3>
                  <a href={info.source} target="_blank" rel="noreferrer">
                    {title} ↗
                  </a>
                </h3>
                {description}
                <small>
                  {info.license} · {info.version.slice(0, 8)}
                </small>
              </div>
              {sample ? (
                <div className="sample">
                  <b>{fmt.format(total(sample.splits))} rows</b>
                  <small>
                    {fmt.format(total(sample.masked))} masked · Seed {sample.seed}
                  </small>
                  <div className="splitBar" aria-hidden="true">
                    {Object.entries(sample.splits).map(([k, n]) => (
                      <span key={k} style={{ flex: n }} />
                    ))}
                  </div>
                  <div className="splitCounts">
                    {Object.entries(sample.splits).map(([k, n]) => (
                      <span key={k}>
                        {k}
                        <strong>{fmt.format(n)}</strong>
                      </span>
                    ))}
                  </div>
                </div>
              ) : (
                <span>{key === 'salt' ? 'Gated' : 'No local sample'}</span>
              )}
            </div>
          )
        })}
        <div className="source">
          <div>
            <h3>Campus Store</h3>Synthetic teaching fixture
            <small>Excluded from training and evaluation</small>
          </div>
          <b>{published ? published.fixture + ' payments' : 'Teaching only'}</b>
        </div>
      </section>
      <section className="reviewSheet">
        <h3>Training history and performance</h3>
        <p>No training runs published. Model scores and PostgreSQL timing comparisons are pending.</p>
      </section>
      <button className="link" onClick={back}>
        ← Back to report
      </button>
    </div>
  )
}
