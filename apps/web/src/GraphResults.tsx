type Method = 'baseline' | 'xgboost' | 'graph'
type Source = 'synthetic' | 'rel-f1'
type Scores = { coverage: number; top1: number; recall3: number; mrr: number }
type Epoch = Scores & { epoch: number; loss: number; seconds: number }
type Fit = {
  source: Source
  seed: number
  train: number
  supervised: number
  validation: number
  best_epoch: number
  training_s: number
  inference_ms: number
  peak_mib: number
  scores: Record<Method, Scores>
  history: Epoch[]
}
type Choice = { default: Method; means: Record<Method, Scores> }
type Report = {
  schema: string
  s07: string
  id: string
  records: Fit[]
  selection: Record<Source, Choice>
}

const published = import.meta.glob<Report>('./graph.local.json', {
  eager: true,
  import: 'default',
})['./graph.local.json']
const methods: Method[] = ['baseline', 'xgboost', 'graph']
const percent = (v: number) => (v * 100).toFixed(2) + '%'

function Validation({ fit, choice }: { fit: Fit; choice: Choice }) {
  const synthetic = fit.source === 'synthetic'
  const labels = {
    baseline: synthetic ? 'Nearest time' : 'Recent team',
    xgboost: 'XGBoost',
    graph: 'GraphSAGE',
  }
  const winner = choice.default
  const series = fit.history.map((h) => h.mrr)
  const lo = Math.min(...series)
  const span = Math.max(...series) - lo
  const x = (i: number) => 6 + (288 * i) / Math.max(1, series.length - 1)
  const y = (v: number) => (span ? 53 - ((v - lo) / span) * 46 : 30)
  return (
    <section className="fit graphFit" data-graph={fit.source}>
      <h4>{synthetic ? 'Synthetic receipts' : 'RelBench F1 constructors'}</h4>
      <div className="modelFlag">
        <b>{labels[winner]} selected</b> Mean validation MRR across seeds
      </div>
      {methods.map((method) => (
        <div className="fitBar" key={method}>
          <span>{labels[method]}</span>
          <span aria-hidden="true">
            <i
              className={method === winner ? 'learned' : ''}
              style={{ width: choice.means[method].mrr * 100 + '%' }}
            />
          </span>
          <strong>{choice.means[method].mrr.toFixed(4)}</strong>
        </div>
      ))}
      <p>
        {winner === 'graph'
          ? 'GraphSAGE led the strongest baseline by ' +
            (
              choice.means.graph.mrr - Math.max(choice.means.xgboost.mrr, choice.means.baseline.mrr)
            ).toFixed(4)
          : labels[winner] +
            ' matched or exceeded GraphSAGE by ' +
            (choice.means[winner].mrr - choice.means.graph.mrr).toFixed(4)}{' '}
        MRR.
      </p>
      <p>
        Seed {fit.seed} · {fit.supervised} of {fit.train} training queries had a candidate match.
        All {fit.validation} validation queries count.
      </p>
      <dl className="graphStats">
        <div>
          <dt>Best epoch</dt>
          <dd>
            {fit.best_epoch} / {series.length}
          </dd>
        </div>
        <div>
          <dt>Training</dt>
          <dd>{fit.training_s.toFixed(2)} s</dd>
        </div>
        <div>
          <dt>Peak memory</dt>
          <dd>{fit.peak_mib.toFixed(1)} MiB</dd>
        </div>
        <div>
          <dt>Inference</dt>
          <dd>{fit.inference_ms.toFixed(4)} ms</dd>
        </div>
      </dl>
      <details>
        <summary>Validation metrics · Seed {fit.seed}</summary>
        <div className="graphGrid">
          {methods.map((m) => (
            <div className="fitMetrics" key={m}>
              <b>{labels[m]}</b>
              <div className="resultHead">
                <span>Coverage</span>
                <strong>{percent(fit.scores[m].coverage)}</strong>
              </div>
              <div className="resultHead">
                <span>Top 1</span>
                <strong>{percent(fit.scores[m].top1)}</strong>
              </div>
              <div className="resultHead">
                <span>Recall@3</span>
                <strong>{percent(fit.scores[m].recall3)}</strong>
              </div>
              <div className="resultHead">
                <span title="Mean reciprocal rank · higher is better">MRR</span>
                <strong>{fit.scores[m].mrr.toFixed(4)}</strong>
              </div>
            </div>
          ))}
        </div>
      </details>
      <details>
        <summary>GraphSAGE epoch history · Seed {fit.seed}</summary>
        <p>Validation MRR by epoch. The dot marks the selected checkpoint.</p>
        <svg
          viewBox="0 0 300 60"
          role="img"
          aria-label={'Validation MRR by epoch, best at epoch ' + fit.best_epoch}
          className="fitCurve"
        >
          <polyline
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            points={series.map((v, i) => [x(i), y(v)].join(',')).join(' ')}
          />
          <circle
            cx={x(fit.best_epoch - 1)}
            cy={y(series[fit.best_epoch - 1])}
            r="4"
            fill="var(--accent)"
            stroke="currentColor"
          />
        </svg>
        <table
          className="epochTable"
          aria-label="Measured GraphSAGE training loss and validation MRR"
        >
          <thead>
            <tr>
              <th>Epoch</th>
              <th>Loss</th>
              <th>MRR</th>
              <th>Seconds</th>
            </tr>
          </thead>
          <tbody>
            {fit.history.map((h) => (
              <tr key={h.epoch} className={h.epoch === fit.best_epoch ? 'selectedEpoch' : ''}>
                <th scope="row">
                  {h.epoch}
                  {h.epoch === fit.best_epoch ? ' ✓' : ''}
                </th>
                <td>{h.loss.toFixed(4)}</td>
                <td>{h.mrr.toFixed(4)}</td>
                <td>{h.seconds.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  )
}

export function GraphResults({ run, seed }: { run: string; seed: number }) {
  const data = published?.schema === 'graph-v1' && published.s07 === run ? published : undefined
  if (!data)
    return (
      <p>GraphSAGE comparison pending for this baseline run. Existing rankings remain available.</p>
    )
  return (
    <div className="graphResults">
      <h3>GraphSAGE comparison</h3>
      <p>
        Each task uses the same candidates for all three methods. Mean reciprocal rank (MRR) rewards
        putting the correct answer near the top. Missing answers score zero.
      </p>
      <small>Offline selection · {data.id} · Validation only</small>
      {data.records
        .filter((r) => r.seed === seed)
        .map((r) => (
          <Validation fit={r} choice={data.selection[r.source]} key={r.source + '-' + seed} />
        ))}
      <p>
        GraphSAGE timings use one CPU thread. Inference is the warm batch time per query, excluding
        graph construction. Memory is the peak for the whole training process.
      </p>
    </div>
  )
}
