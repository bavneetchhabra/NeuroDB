import { ExplainResearch } from './Explanations'
import { Evidence } from './Evidence'
import { Training } from './Training'
import { useEffect, useRef, useState } from 'react'
import sources from '../../../experiments/sources.json'
import './research.css'

type Counts = Record<'train' | 'validation' | 'test', number>
type Profile = { seed: number; splits: Counts; masked: Counts }
type Report = {
  samples?: Record<string, Profile>
  cohorts?: Record<string, Record<string, Profile>>
  fixture: number
  salt?: { train: number; validation: number; items: number } | null
}
const published = import.meta.glob<Report>('./research.local.json', {
  eager: true,
  import: 'default',
})['./research.local.json']
const fmt = new Intl.NumberFormat('en-US')
const total = (counts: Counts) => counts.train + counts.validation + counts.test
const datasets = [
  ['synthetic', 'Synthetic scale', 'INR captures · link ranking and amount stress'],
  ['olist', 'Olist', 'BRL payments · amount stress and runtime'],
  ['rel-f1', 'Stanford RelBench', 'Formula 1 results · constructor links and runtime'],
  ['salt', 'SAP SALT', 'Enterprise sales documents · runtime'],
] as const

function SplitCounts({ splits }: { splits: Partial<Counts> }) {
  const entries = Object.entries(splits)
  return (
    <>
      <div className="splitBar" aria-hidden="true">
        {entries.map(([key, n]) => (
          <span key={key} style={{ flex: n }} />
        ))}
      </div>
      <div className="splitCounts">
        {entries.map(([key, n]) => (
          <span key={key}>
            {key}
            <strong>{fmt.format(n)}</strong>
          </span>
        ))}
      </div>
    </>
  )
}

export function Research({ back }: { back: () => void }) {
  const seeds = Object.keys(published?.cohorts || {})
  const [seed, chooseSeed] = useState(seeds[0] || '')
  const counts = published?.cohorts?.[seed] || published?.samples
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    document.getElementById('reports')?.scrollIntoView()
  }, [])
  return (
    <div className="desk research">
      <div className="micro">Experiments · Offline research</div>
      <h2 ref={heading} tabIndex={-1}>
        Does the receipt choice work?
      </h2>
      <p>
        The blind test below measures the main idea with the earlier one-check rule. The app now
        looks two checks ahead, which was tested separately. The models and datasets that follow are
        supporting experiments. None of them can change a report’s total or range.
      </p>
      <Evidence />
      <h3>Supporting experiments</h3>
      <p>
        Masked links are simulated errors. Each seed changes which links are hidden. Synthetic
        counts include injected retries.
      </p>
      {seeds.length > 0 && (
        <label className="researchSeed">
          Experiment seed
          <select value={seed} onChange={(e) => chooseSeed(e.target.value)}>
            {seeds.map((id) => (
              <option key={id}>{id}</option>
            ))}
          </select>
        </label>
      )}
      <section className="reviewSheet">
        {datasets.map(([key, title, description]) => {
          const info =
            key === 'synthetic'
              ? { source: '', license: 'Local generator', version: 'research-v1' }
              : sources[key]
          const sample = counts?.[key]
          return (
            <div className="source" key={key}>
              <div>
                <h3>
                  {info.source ? (
                    <a href={info.source} target="_blank" rel="noreferrer">
                      {title} ↗
                    </a>
                  ) : (
                    title
                  )}
                </h3>
                {description}
                <small>
                  {info.license} ·{' '}
                  {info.version.length > 12 ? info.version.slice(0, 8) : info.version}
                </small>
              </div>
              {key === 'salt' && published?.salt ? (
                <div className="sample">
                  <b>{fmt.format(published.salt.train + published.salt.validation)} documents</b>
                  <small>
                    {fmt.format(published.salt.items)} line items · Official test excluded
                  </small>
                  <SplitCounts
                    splits={{ train: published.salt.train, validation: published.salt.validation }}
                  />
                  <small>
                    Only training documents enter the SQL lab. All seeds use the same documents.
                  </small>
                </div>
              ) : sample ? (
                <div className="sample">
                  <b>{fmt.format(total(sample.splits))} rows</b>
                  <small>
                    {fmt.format(total(sample.masked))} masked · Seed {sample.seed}
                  </small>
                  <SplitCounts splits={sample.splits} />
                </div>
              ) : key === 'salt' ? (
                <div className="saltAccess">
                  <b>Gated · awaiting import</b>
                  <details>
                    <summary>How to connect SALT</summary>
                    <p>
                      Review the{' '}
                      <a href={info.source} target="_blank" rel="noreferrer">
                        publisher’s access terms
                      </a>{' '}
                      in your own account. Once authorized, sign in locally and run{' '}
                      <code>make salt</code>. Credentials stay outside NeuroDB.
                    </p>
                  </details>
                </div>
              ) : (
                <span>No local sample</span>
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
      <ExplainResearch />
      <Training seed={seed} />
      <button className="link" onClick={back}>
        ← Back to report
      </button>
    </div>
  )
}
