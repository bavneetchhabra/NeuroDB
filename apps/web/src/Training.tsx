import { GraphResults } from './GraphResults'

type Task = 'ranking' | 'runtime' | 'amount' | 'anomaly'
type Fit = {
  task: Task
  source: string
  seed: number
  state: 'complete' | 'pending'
  train: number
  validation: number
  steps: number
  seconds: number
  positives?: number
  train_pairs?: number
  validation_pairs?: number
  history?: number[]
  train_groups?: number
  validation_groups?: number
  scores: Record<string, Record<string, number>>
}
type Report = { id: string; schema: string; records: Fit[] }
const trained = import.meta.glob<Report>('./models.local.json', { eager: true, import: 'default' })[
  './models.local.json'
]
const names: Record<string, string> = {
  median: 'Template median',
  cost: 'Planner cost',
  xgboost: 'XGBoost',
  forest: 'Isolation Forest',
  rules: 'Rules',
}
const labels: Record<string, string> = {
  precision: 'Precision at 5%',
  recall: 'Recall at 5%',
  average_precision: 'Average precision',
  coverage: 'Candidate recall',
  top1: 'Top 1',
  recall3: 'Recall at 3',
  mrr: 'Mean reciprocal rank',
  mae_ms: 'Mean absolute error',
  q_error: 'Median Q-error',
}
const format = (n: number) => n.toLocaleString('en-US')
const runtimeTitle: Record<string, string> = {
  synthetic: 'Synthetic',
  olist: 'Olist',
  'rel-f1': 'RelBench F1',
  salt: 'SAP SALT',
}
const title = (r: Fit) =>
  r.task === 'amount'
    ? (r.source === 'olist' ? 'Olist · BRL' : 'Synthetic · INR') + ' amount stress'
    : r.task === 'anomaly'
      ? 'DataDNA · receipt anomalies'
      : r.task === 'runtime'
        ? 'QueryMind · ' + runtimeTitle[r.source] + ' runtime'
        : r.source === 'rel-f1'
          ? 'RelBench · constructor links'
          : 'ProofDB · missing receipts'
const display = (k: string, x: number) =>
  k === 'mae_ms'
    ? x.toFixed(4) + ' ms'
    : k === 'q_error'
      ? x.toFixed(3) + '×'
      : k === 'mrr'
        ? x.toFixed(4)
        : (100 * x).toFixed(2) + '%'
function History({ values, metric }: { values: number[]; metric: string }) {
  const lo = Math.min(...values)
  const high = Math.max(...values)
  const points = values
    .map((y, i) =>
      [(i * 300) / (values.length - 1), 3 + (50 * (high - y)) / (high - lo || 1)].join(','),
    )
    .join(' ')
  return (
    <details>
      <summary>Training curve · {metric}</summary>
      <svg
        className="fitCurve"
        viewBox="0 0 300 56"
        role="img"
        aria-label={
          metric +
          ' from ' +
          values[0].toFixed(4) +
          ' to ' +
          values.at(-1)!.toFixed(4) +
          ' over ' +
          values.length +
          ' rounds'
        }
      >
        <polyline
          points={points}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinejoin="round"
        />
      </svg>
      <div className="resultHead">
        <span>Round 1 · {values[0].toFixed(4)}</span>
        <span>
          Round {values.length} · {values.at(-1)!.toFixed(4)}
        </span>
      </div>
    </details>
  )
}
function Comparison({ r }: { r: Fit }) {
  if (r.state === 'pending')
    return (
      <section className="fit">
        <h4>{title(r)}</h4>Pending · insufficient labels
      </section>
    )
  const runtime = r.task === 'runtime'
  const models = runtime
    ? ['median', 'cost', 'xgboost']
    : r.task === 'ranking'
      ? ['baseline', 'xgboost']
      : ['rules', 'forest']
  const columns = runtime
    ? ['mae_ms', 'q_error']
    : r.task === 'ranking'
      ? ['coverage', 'top1', 'recall3', 'mrr']
      : ['precision', 'recall', 'average_precision']
  const metric = runtime ? 'mae_ms' : r.task === 'ranking' ? 'mrr' : 'precision'
  const name = (m: string) =>
    m === 'baseline'
      ? r.source === 'rel-f1'
        ? 'Most recent team'
        : 'Nearest time'
      : m === 'rules' && r.task === 'amount'
        ? 'Upper whisker'
        : names[m]
  const maximum = Math.max(...models.map((k) => r.scores[k][metric]), 0.000001)
  return (
    <section className="fit" data-fit={r.task + '-' + r.source}>
      <div className="resultHead">
        <h4>{title(r)}</h4>
        <small>
          {r.seconds.toFixed(2)} s · {r.steps} {r.history ? 'rounds' : 'trees'}
        </small>
      </div>
      <p>
        {format(r.train)} training · {format(r.validation)} validation{' '}
        {r.task === 'ranking' ? 'queries' : runtime ? 'measurements' : 'rows'}
      </p>
      {runtime && (
        <p>
          Seeds 42, 73 and 101 · {r.train_groups} training and {r.validation_groups} validation
          configurations. Lower is better.
        </p>
      )}
      {r.positives !== undefined && (
        <p>{format(r.positives)} injected errors in validation · 5% review budget</p>
      )}
      {r.validation_pairs !== undefined && (
        <p>{format(r.validation_pairs)} candidates in validation · ties share credit</p>
      )}
      <div
        className="micro"
        title={
          metric === 'mrr'
            ? 'MRR · Mean of reciprocal ranks. Missing targets earn zero.'
            : metric === 'mae_ms'
              ? 'MAE · Mean absolute prediction error in milliseconds.'
              : undefined
        }
      >
        {labels[metric]}
      </div>
      {models.map((m, i) => (
        <div className="fitBar" key={m}>
          <span>{name(m)}</span>
          <span aria-hidden="true">
            <i
              className={i === models.length - 1 ? 'learned' : ''}
              style={{ width: (100 * r.scores[m][metric]) / maximum + '%' }}
            />
          </span>
          <strong>{display(metric, r.scores[m][metric])}</strong>
        </div>
      ))}
      <details>
        <summary>All validation metrics</summary>
        {models.map((m) => (
          <div className="fitMetrics" key={m}>
            <b>{name(m)}</b>
            {columns.map((k) => (
              <div className="resultHead" key={k}>
                <span>{labels[k]}</span>
                <strong>{display(k, r.scores[m][k])}</strong>
              </div>
            ))}
          </div>
        ))}
      </details>
      {r.history && (
        <History values={r.history} metric={runtime ? 'RMSE on log time' : 'log loss'} />
      )}
    </section>
  )
}
export function Training({ seed }: { seed: string }) {
  const report = trained?.schema === 'baselines-v1' ? trained : undefined
  return (
    <section className="reviewSheet training">
      {report && <GraphResults run={report.id} seed={Number(seed || 42)} />}
      <h3>Training history and performance</h3>
      {!report ? (
        <p>No training runs published. Rule-based checks remain available.</p>
      ) : (
        <>
          <div className="micro">Validation only · Seed {seed || 42}</div>
          <p className="fitId">Run {report.id}</p>
          <p>
            Compare methods within each task. Amount stress multiplies 1% of values by ten.
            Constructor links use earlier races only. These scores use validation data only.
          </p>
          {report.records
            .filter((r) => r.seed === Number(seed || 42) || r.task === 'runtime')
            .map((r) => (
              <Comparison r={r} key={r.task + r.source} />
            ))}
          <p>
            QueryMind compares predictions against measured PostgreSQL times. Each dataset has a
            separate fit. Timings depend on this machine and workload.
          </p>
        </>
      )}
    </section>
  )
}
