import { useState } from 'react'
import { money } from './client'

const policies = {
  random: 'Random',
  largest: 'Largest amount',
  margin: 'Smallest score gap',
  guaranteed: 'Guaranteed reduction',
}
type Row = {
  policy: keyof typeof policies
  budget: number
  reduction: number
  unresolved: number
  contains: number
  checks_to_zero: number | null
  elapsed_ms: number
  abstained: number
}
type Model = {
  task: string
  source: string
  model: string
  n: number
  selected: boolean
  means: Record<string, number>
  sd: Record<string, number>
}
type Results = {
  id: string
  schema: string
  selection: { id: string; s07: string }
  frozen: number
  fresh: number
  cases: { eligible: number; initially_resolved: number; excluded: number }
  policies: Row[]
  comparison: Model[]
  evidence: {
    city: string
    fixed_paise: number
    worlds: {
      total_paise: number
      links: { receipt: string; order: string; city: string; amount_paise: number }[]
    }[]
    assumptions: string[]
  }
}
const all = import.meta.glob<Results>('./evidence.local.json', { eager: true, import: 'default' })[
  './evidence.local.json'
]
const current = import.meta.glob<{ id: string }>(['./graph.local.json', './models.local.json'], {
  eager: true,
  import: 'default',
})
const pct = (x: number) => (x * 100).toFixed(1) + '%'
const sources: Record<string, string> = {
  synthetic: 'Synthetic',
  'rel-f1': 'RelBench F1',
  olist: 'Olist',
  salt: 'SAP SALT',
}
const models: Record<string, string> = {
  graph: 'GraphSAGE',
  xgboost: 'XGBoost',
  rules: 'Rules',
  forest: 'Isolation Forest',
  cost: 'Planner cost',
  median: 'Template median',
}

function Comparison({ rows }: { rows: Model[] }) {
  const [task, change] = useState('ranking')
  const ranking = task === 'ranking' || task.startsWith('stress')
  const key = ranking ? 'mrr' : task === 'runtime' ? 'mae_ms' : 'recall'
  return (
    <details className="modelEvidence">
      <summary>Held-out results by source</summary>
      <label>
        Task
        <select value={task} onChange={(e) => change(e.target.value)}>
          <option value="ranking">Link ranking</option>
          <option value="stress-1">1% missing links</option>
          <option value="stress-15">15% missing links</option>
          <option value="anomaly">Mixed errors</option>
          <option value="amount">Amount stress</option>
          <option value="runtime">PostgreSQL runtime</option>
        </select>
      </label>
      <p>
        {ranking
          ? 'Mean reciprocal rank across all masked links. A star marks the validation choice. Receipt and constructor tasks are separate.'
          : task === 'runtime'
            ? 'Mean absolute error in milliseconds on reserved workloads. Lower is better.'
            : 'Recall at 5% review. Errors are injected into separate copies.'}
      </p>
      <small>Mean ± sample SD across three seeds. Counts include repeated evaluations.</small>
      {rows
        .filter((r) => r.task === task)
        .map((r) => (
          <div className="resultMetric" key={r.source + r.model}>
            <div>
              {sources[r.source]} · {r.n}{' '}
              <small>
                {models[r.model] || (r.source === 'synthetic' ? 'Nearest time' : 'Recent team')}
                {r.selected ? ' ★' : ''}
              </small>
            </div>
            <b>
              {r.means[key].toFixed(4)} ± {r.sd[key].toFixed(4)}
              {key === 'mae_ms' ? ' ms' : ''}
            </b>
          </div>
        ))}
    </details>
  )
}

export function Evidence() {
  const [budget, setBudget] = useState(1)
  if (
    !all ||
    all.schema !== 'evidence-v1' ||
    current['./graph.local.json']?.id !== all.selection.id ||
    current['./models.local.json']?.id !== all.selection.s07
  ) {
    return <p>Blind evaluation pending for this model selection.</p>
  }
  const info = all.cases
  const base = '/evidence/' + all.id + '/'
  const sample = all.evidence
  return (
    <section className="training reviewSheet blindResults" aria-label="Blind evaluation">
      <div className="micro">Blind evaluation · All seeds</div>
      <h3>Which receipt should we check?</h3>
      <p>
        We tested {all.frozen + all.fresh} cases. {info.eligible} had an uncertain city total,{' '}
        {info.initially_resolved} were already exact and {info.excluded} had no feasible match.
      </p>
      <div className="fit">
        <h4>Mean reduction in interval width</h4>
        <label className="budgetPick">
          Receipt budget
          <select value={budget} onChange={(e) => setBudget(Number(e.target.value))}>
            {[0, 1, 3].map((n) => (
              <option key={n} value={n}>
                {n} {n === 1 ? 'check' : 'checks'}
              </option>
            ))}
          </select>
        </label>
        {all.policies
          .filter((p) => p.budget === budget)
          .map((p) => (
            <div key={p.policy} data-policy={p.policy}>
              <div className="fitBar">
                <span>{policies[p.policy]}</span>
                <span aria-hidden="true">
                  <i
                    className={p.policy === 'guaranteed' ? 'learned' : ''}
                    style={{ width: pct(p.reduction) }}
                  />
                </span>
                <strong>{pct(p.reduction)}</strong>
              </div>
              <small>
                {pct(p.unresolved)} unresolved · {pct(p.contains)} contained ·{' '}
                <span>{p.elapsed_ms.toFixed(2)} ms</span>
              </small>
            </div>
          ))}
        <p>
          A narrower range leaves fewer possible totals. A correct exact result must equal the hidden
          total. A range that misses it earns zero credit.
        </p>
        <small>
          Guaranteed reduction stops when no single check guarantees progress. A small model score gap
          indicates a close ranking, without a calibrated probability.
        </small>
        <details>
          <summary>Two possible worlds · {sample.city}</summary>
          <p>Unscored example with {money(sample.fixed_paise)} already linked.</p>
          <div className="graphGrid">
            {sample.worlds.map((w, i) => (
              <div className="fitMetrics" key={i}>
                <b>
                  {i === 0 ? 'Low' : 'High'} · {money(w.total_paise)}
                </b>
                {w.links.map((link) => (
                  <div key={link.receipt}>
                    {link.receipt} → {link.order} · {link.city} · {money(link.amount_paise)}
                  </div>
                ))}
              </div>
            ))}
          </div>
          <ul>
            {sample.assumptions.map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
        </details>
        <Comparison rows={all.comparison} />
        <div className="evidenceActions">
          <a href={base + 'index.html'} target="_blank" rel="noreferrer">
            Open printable report ↗
          </a>
          <a href={base + 'evidence.json'} download>
            JSON
          </a>
          <a href={base + 'measurements.csv'} download>
            Measurements CSV
          </a>
        </div>
        <small>Evidence v1 · {all.id}</small>
      </div>
    </section>
  )
}
