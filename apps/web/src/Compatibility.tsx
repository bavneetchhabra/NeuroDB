import { useState } from 'react'
import { ExplainAnomaly } from './Explanations'

export type Mode = 'auto' | 'hybrid' | 'rules'
type Assessment = {
  title: string
  status: string
  reason: string
  action: string
  fields: string[]
  version?: string
  warnings: string[]
  missing: string[]
}
type Measure = {
  feature: string
  n: number
  training_n: number
  training: number
  uploaded?: number
  gap?: number
  warning: boolean
}
export type CompatibilityReport = {
  name: string
  records: number
  schema: Record<
    string,
    { columns: string[]; types: string[]; mapping: Record<string, string>; count: number }
  >
  models: Record<string, Assessment>
  requested: Mode
  eligible: string[]
  active: string[]
  training_run?: string
  preprocessing?: string
  drift: Measure[]
  reviewed?: { version: number; links: number; excluded: number }
  anomalies?: {
    flagged: number
    n: number
    threshold: number
    top: { payment_id: string; score: number }[]
  }
}
const labels = { auto: 'Automatic', rules: 'Rules only', hybrid: 'Hybrid' }
const fmt = (n?: number) => (n == null ? '—' : Number(n.toPrecision(4)).toString())
function ModelRow({ model: m }: { model: Assessment }) {
  return (
    <details className="modelRow">
      <summary>
        <span>{m.title}</span> <small>{m.status}</small>
      </summary>
      <strong>Why this model?</strong>
      <p>
        {m.reason} {m.action}
      </p>
      {m.version && (
        <p>
          Version · <code>{m.version}</code>
        </p>
      )}
      {!!m.fields.length && <p>Inputs in order · {m.fields.join(' · ')}</p>}
      {!!m.missing.length && <p>Required · {m.missing.join(', ')}</p>}
      {!!m.warnings.length && (
        <ul>
          {m.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
    </details>
  )
}
function Drift({ data }: { data: Measure[] }) {
  const [warnings, filter] = useState(false)
  const n = data.filter((x) => x.warning).length
  if (!data.length)
    return (
      <p>
        Distribution compatibility unverified. A valid projection and training reference are
        required.
      </p>
    )
  return (
    <details className="drift">
      <summary>Distribution check · {n} shifts</summary>
      <p>
        Training and upload means with a separate distribution gap. Gaps compare cumulative shares
        at training deciles, hour distributions or activity rates. At least 30 observations per side
        are required. A dash means unverified.
      </p>
      <div className="tools">
        <button onClick={() => filter(!warnings)} disabled={!n}>
          {warnings ? 'Show all features' : 'Show shifts only'}
        </button>
      </div>
      <div
        className="tableBox"
        role="region"
        tabIndex={0}
        aria-label="Training and upload comparison"
      >
        <table>
          <thead>
            <tr>
              <th>Feature</th>
              <th>Train · n</th>
              <th>Upload · n</th>
              <th>Gap</th>
            </tr>
          </thead>
          <tbody>
            {data
              .filter((x) => !warnings || x.warning)
              .map((x) => (
                <tr key={x.feature}>
                  <td>
                    {x.feature.replaceAll('_', ' ')} {x.warning && <strong>· Shift</strong>}
                  </td>
                  <td>
                    {fmt(x.training)} · {x.training_n}
                  </td>
                  <td>
                    {fmt(x.uploaded)} · {x.n}
                  </td>
                  <td>
                    {fmt(x.gap)}
                    {x.gap != null && (
                      <span className="gapTrack">
                        <i style={{ width: Math.min(100, x.gap * 100) + '%' }} />
                      </span>
                    )}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <p>
        Bars stop at 1. Review gaps from 0.25 for model inputs, 0.15 for shares and 0.50 relative
        change for captures per active day. These are review thresholds.
      </p>
    </details>
  )
}

export function Compatibility({
  data: d,
  run,
  name,
  mode,
  choose,
  disabled,
}: {
  data: CompatibilityReport
  run?: string
  name?: string
  mode?: Mode
  choose?: (mode: Mode) => void
  disabled?: boolean
}) {
  const selected = mode || d.requested
  const active = selected === 'rules' ? [] : d.eligible
  const a = d.anomalies
  return (
    <section className="studio compatibility" aria-label="AI Compatibility">
      <h3>AI Compatibility</h3>
      <p>
        <strong>{name || d.name || 'Untitled import'}</strong> · {d.records.toLocaleString()}{' '}
        records
      </p>
      {d.reviewed && (
        <p>
          Rechecked for version {d.reviewed.version} · {d.reviewed.links} approved{' '}
          {d.reviewed.links === 1 ? 'link' : 'links'}, {d.reviewed.excluded} excluded{' '}
          {d.reviewed.excluded === 1 ? 'retry' : 'retries'}. Models read the corrected links.
        </p>
      )}
      <details>
        <summary>Detected schema</summary>
        {Object.entries(d.schema).map(([k, f]) => (
          <div key={k}>
            <h4>
              {k} · {f.count}
            </h4>
            {Object.entries(f.mapping).map(([field, col]) => (
              <div key={field}>
                {field} ← {col || 'Unmapped'} {f.types[f.columns.indexOf(col)]}
              </div>
            ))}
          </div>
        ))}
        {!Object.keys(d.schema).length && <p>Original field mapping unavailable.</p>}
      </details>
      <p>
        Training · {d.training_run || 'unavailable'}
        <br />
        Preprocessing · {d.preprocessing || 'unverified'}
      </p>
      {['anomaly', 'ranking', 'runtime'].map((k) => (
        <ModelRow key={k} model={d.models[k]} />
      ))}
      <details>
        <summary>Offline research models</summary>
        {Object.entries(d.models)
          .filter(([k]) => !['anomaly', 'ranking', 'runtime'].includes(k))
          .map(([k, m]) => (
            <ModelRow key={k} model={m} />
          ))}
      </details>
      <Drift data={d.drift} />
      {!!d.drift.some((x) => x.warning) && (
        <p>Training and upload distributions differ. Check the shifts before using model advice.</p>
      )}
      {choose && (
        <div className="tools">
          <label>
            Analysis mode
            <select
              disabled={disabled}
              value={selected}
              onChange={(e) => choose(e.target.value as Mode)}
            >
              {(['auto', 'rules', 'hybrid'] as const).map((k) => (
                <option key={k} value={k} disabled={k === 'hybrid' && !d.eligible.length}>
                  {labels[k]}
                </option>
              ))}
            </select>
          </label>
        </div>
      )}
      <p role="status">
        <strong>
          {labels[selected]} ·{' '}
          {active.length
            ? 'Rules + ' + active.map((k) => d.models[k].title.split(' ·')[0]).join(' + ')
            : 'Deterministic matching'}
        </strong>
      </p>
      {!d.eligible.length && (
        <p>
          Hybrid requires at least one eligible model. Open a model above for the reason and
          suggested correction.
        </p>
      )}
      {active.length > 0 && (
        <p>
          Scores are advisory and uncalibrated. DataDNA determines candidates. Only ProofDB computes
          conditional bounds. No automatic approvals.
        </p>
      )}
      {a && run && (
        <details className="outliers">
          <summary>
            Review anomaly scores · {a.flagged} flagged of {a.n}
          </summary>
          <p>
            All captures in {d.reviewed ? 'version ' + d.reviewed.version : 'the original version'},
            across the full import. Showing the {a.top.length} highest scores. Review threshold{' '}
            {fmt(a.threshold)} comes from the 95th percentile of synthetic training scores.
          </p>
          <ExplainAnomaly
            run={run}
            rows={a.top}
            threshold={a.threshold}
            version={d.models.anomaly.version}
          />
        </details>
      )}
      {run && active.includes('ranking') && (
        <p>
          Use Analyze payments → Explore relationships to compare ranked candidates in this report
          window.
        </p>
      )}
    </section>
  )
}
