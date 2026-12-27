import { useState, useEffect } from 'react'
import { api } from './client'
import type { Finding } from './Analysis'
import type { Run } from './Workspace'

export function downloadJSON(name: string, body: unknown) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(body, null, 2)], { type: 'application/json' }),
  )
  link.download = name + '.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
type Local = {
  base: number
  values: number[]
  effects: number[]
  output: number
  milliseconds?: number
  actual?: number
  anomaly?: number
  version?: string
}
type Model = {
  scale: string
  fields: string[]
  importance: number[]
  n: number
  sample: Local[]
  version: string
}
const labels = {
  ranking: 'XGBoost · Candidate ranking',
  runtime: 'XGBoost · Runtime',
  anomaly: 'Isolation Forest · Anomaly',
}
type Task = keyof typeof labels
type Export = { run: string; library: string; models: Record<Task, Model> }
const saved = import.meta.glob<Export>('./explain.local.json', { eager: true, import: 'default' })[
  './explain.local.json'
]
const published = import.meta.glob<{ id: string }>('./models.local.json', {
  eager: true,
  import: 'default',
})['./models.local.json']
const available = saved && saved.run === published?.id
export const validationTimings = available ? saved.models.runtime.sample : undefined
const fmt = (v: number) => Number(v.toPrecision(5)).toString()
const display = (field: string) => field.replaceAll('_', ' ')
function Chart({ task, row, title }: { task: Task; row: Local; title: string }) {
  const model = saved.models[task]
  const [mode, show] = useState('Contributions')
  const [feature, focus] = useState(() =>
    row.effects.map(Math.abs).indexOf(Math.max(...row.effects.map(Math.abs))),
  )
  const global = mode === 'Global',
    fall = mode === 'Waterfall'
  const values = global ? model.importance : row.effects
  let at = row.base
  const bars = values.map((v) => {
    const a = fall ? at : 0
    at += v
    return [a, a + v]
  })
  const min = Math.min(...bars.flat()),
    width = Math.max(...bars.flat()) - min || 1
  const effect = values[feature],
    field = display(model.fields[feature])
  return (
    <div className="shapSheet">
      <h4>
        {title} · {fmt(row.output)}
      </h4>
      <p>
        {labels[task]} · {model.version}
      </p>
      <p>{model.scale}</p>
      {row.actual != null && (
        <p>
          Predicted {fmt(row.milliseconds!)} ms · measured median {fmt(row.actual)} ms
        </p>
      )}
      {row.anomaly != null && (
        <p>Anomaly score {fmt(row.anomaly)} · Inputs below precede training standardization.</p>
      )}
      <div className="tools">
        {['Contributions', 'Waterfall', 'Global'].map((m) => (
          <button key={m} aria-pressed={m === mode} onClick={() => show(m)}>
            {m}
          </button>
        ))}
      </div>
      <p>
        {global
          ? 'Mean absolute contribution across ' + model.n + ' synthetic validation inputs.'
          : 'Base ' + fmt(row.base) + ' plus signed effects → ' + fmt(row.output)}
      </p>
      {bars.map(([a, b], i) => (
        <button
          key={i}
          className="effect"
          aria-pressed={i === feature}
          onClick={() => focus(i)}
          title={model.fields[i] + ' · ' + values[i]}
        >
          <span>
            {display(model.fields[i])} {global ? '' : '· ' + fmt(row.values[i])}
          </span>
          <strong>
            {values[i] > 0 && !global ? '+' : ''}
            {fmt(values[i])}
          </strong>
          <span className="rail">
            <i
              style={{
                left: ((Math.min(a, b) - min) / width) * 100 + '%',
                width: (Math.abs(a - b) / width) * 100 + '%',
                background: values[i] < 0 ? '#be4b27' : '#157269',
              }}
            />
          </span>
        </button>
      ))}
      <p role="status">
        {global
          ? 'Across validation inputs, ' +
            field +
            ' contributes ' +
            fmt(effect) +
            ' on average in absolute terms.'
          : field +
            ' = ' +
            fmt(row.values[feature]) +
            (effect === 0
              ? ' has zero assigned effect.'
              : ' shifts the output ' +
                (effect < 0 ? 'down' : 'up') +
                ' by ' +
                fmt(Math.abs(effect)) +
                '.')}
      </p>
      <div className="tools">
        <button
          onClick={() =>
            downloadJSON('neurodb-shap', {
              title,
              task,
              run: saved.run,
              library: saved.library,
              version: model.version,
              scale: model.scale,
              fields: model.fields,
              importance: model.importance,
              n: model.n,
              row,
            })
          }
        >
          Export explanation
        </button>
      </div>
    </div>
  )
}
function Notice() {
  return (
    <p>
      <abbr title="SHapley Additive exPlanations allocate changes from a reference model output to input features.">
        SHAP
      </abbr>{' '}
      {saved.library} · Tree-path reference. Contributions describe the model. They cannot establish
      causation, verify a receipt or change ProofDB bounds.
    </p>
  )
}
export function ExplainResearch() {
  const [task, choose] = useState<Task>('runtime'),
    [index, set] = useState(0),
    [open, toggle] = useState(false)
  return (
    <div className="studio">
      <details onToggle={(e) => toggle(e.currentTarget.open)}>
        <summary>Explain predictions · SHAP</summary>
        {open &&
          (available ? (
            <>
              <p>
                Offline · Synthetic validation · seed 42 · {saved.run}. Each example uses a saved
                model and its original inputs.
              </p>
              <div className="tools">
                <label>
                  Explanation model
                  <select
                    value={task}
                    onChange={(e) => {
                      choose(e.target.value as Task)
                      set(0)
                    }}
                  >
                    {(Object.keys(labels) as Task[]).map((k) => (
                      <option key={k} value={k}>
                        {labels[k]}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Validation example
                  <select value={index} onChange={(e) => set(+e.target.value)}>
                    {saved.models[task].sample.map((_, i) => (
                      <option key={i} value={i}>
                        {i + 1}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <Chart
                key={task + index}
                task={task}
                row={saved.models[task].sample[index]}
                title={'Example ' + (index + 1)}
              />
              <Notice />
              <p>
                GraphSAGE passes messages between nodes. Explaining it would require testing graph
                masks and their fidelity separately.
              </p>
            </>
          ) : (
            <p>
              Offline explanations unavailable. Run make explain and make web with the published S07
              artifacts.
            </p>
          ))}
      </details>
    </div>
  )
}
export function ExplainLinks({ run, finding }: { run: Run; finding: Finding }) {
  const [open, toggle] = useState(false),
    [pair, select] = useState([0, 1]),
    [rows, set] = useState<Local[]>(),
    [error, fail] = useState('')
  const options = finding.candidates
  const supported = available && saved.models.ranking.version === run.model_versions?.pair_ranker
  useEffect(() => {
    if (!open || !supported) return
    const a = new AbortController()
    set(undefined)
    fail('')
    Promise.all(
      pair
        .slice(0, options.length)
        .map((i) =>
          api<Local>(
            'runs/' +
              run.id +
              '/explanation?' +
              new URLSearchParams({ payment: finding.payment_id, order: options[i].order_id }),
            a.signal,
          ),
        ),
    )
      .then((data) => {
        if (a.signal.aborted) return
        if (
          data.some(
            (r, i) =>
              r.version !== saved.models.ranking.version ||
              Math.abs(r.output - options[pair[i]].rank_score!) > 1e-6,
          )
        )
          throw new Error('Model does not match this report.')
        set(data)
      })
      .catch((e) => {
        if (!a.signal.aborted) fail(e.message)
      })
    return () => a.abort()
  }, [open, supported, run.id, finding, options, pair])
  if (!options.some((c) => c.rank_score != null)) return null
  const delta = rows?.length === 2 ? rows[0].effects.map((x, i) => x - rows[1].effects[i]) : []
  const key = delta.map(Math.abs).indexOf(Math.max(...delta.map(Math.abs)))
  return (
    <div className="studio">
      <button aria-expanded={open} onClick={() => toggle(!open)}>
        {open ? 'Hide explanation' : 'Explain prediction'}
      </button>
      {open &&
        (!supported ? (
          <p role="status">
            This report needs its matching explanation export. Run make explain and make web
            locally.
          </p>
        ) : (
          <>
            <h4>Live pair scores · {finding.payment_id}</h4>
            <p>
              These scores order the candidates. They are not probabilities. Global importance uses
              seed 42 synthetic validation pairs.
            </p>
            <div className="tools">
              {pair.slice(0, options.length).map((v, i) => (
                <label key={i}>
                  Order {i + 1}
                  <select
                    value={v}
                    onChange={(e) => {
                      set(undefined)
                      select(i ? [pair[0], +e.target.value] : [+e.target.value, pair[1]])
                    }}
                  >
                    {options.map((o, j) => (
                      <option key={j} value={j} disabled={j === pair[1 - i]}>
                        {o.order_id}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            {error ? (
              <p role="alert">{error}</p>
            ) : !rows ? (
              <p role="status">Computing feature effects…</p>
            ) : (
              <>
                {key >= 0 && (
                  <p>
                    {Math.abs(rows[0].output - rows[1].output) < 1e-9
                      ? 'The scores tie.'
                      : options[pair[rows[0].output > rows[1].output ? 0 : 1]].order_id +
                        ' ranks higher. The largest absolute difference comes from ' +
                        display(saved.models.ranking.fields[key]) +
                        ' (' +
                        fmt(delta[key]) +
                        ' for the first order minus the second).'}
                  </p>
                )}
                <div className="duo">
                  {rows.map((r, i) => (
                    <Chart key={pair[i]} title={options[pair[i]].order_id} row={r} task="ranking" />
                  ))}
                </div>
                <Notice />
              </>
            )}
          </>
        ))}
    </div>
  )
}

export function ExplainAnomaly({
  run,
  version,
  rows,
  threshold,
}: {
  run: string
  version?: string
  rows: { payment_id: string; score: number }[]
  threshold: number
}) {
  const [index, select] = useState(0),
    [show, toggle] = useState(false),
    [local, set] = useState<Local>(),
    [error, fail] = useState('')
  const supported = available && saved.models.anomaly.version === version
  useEffect(() => {
    if (!show || !supported) return
    const controller = new AbortController()
    api<Local>('runs/' + run + '/anomaly/' + index, controller.signal)
      .then((r) => {
        if (
          r.version !== version ||
          r.anomaly == null ||
          Math.abs(r.anomaly - rows[index].score) > 1e-8
        )
          throw new Error('Explanation does not match the saved score.')
        if (!controller.signal.aborted) set(r)
      })
      .catch((e) => {
        if (!controller.signal.aborted) fail(e.message)
      })
    return () => controller.abort()
  }, [run, version, rows, index, show, supported])
  return (
    <>
      <div className="tools">
        <label>
          Capture by score
          <select
            value={index}
            onChange={(e) => {
              select(+e.target.value)
              set(undefined)
              fail('')
            }}
          >
            {rows.map((r, i) => (
              <option value={i} key={i}>
                {fmt(r.score)} · {r.score >= threshold ? 'Flagged' : 'Below threshold'} ·{' '}
                {r.payment_id}
              </option>
            ))}
          </select>
        </label>
        <button aria-expanded={show} onClick={() => toggle(!show)}>
          {show ? 'Hide anomaly explanation' : 'Explain anomaly'}
        </button>
      </div>
      {show &&
        (!supported ? (
          <p>Restore the matching explanation export with make explain and make web.</p>
        ) : error ? (
          <p role="alert">{error}</p>
        ) : !local ? (
          <p role="status">Calculating SHAP effects…</p>
        ) : (
          <>
            <p>
              Shorter paths isolate a payment sooner. Negative contributions shorten the path and
              raise the anomaly score. Positive contributions reduce it.
            </p>
            <Chart key={index} task="anomaly" row={local} title="Mean path length" />
            <Notice />
          </>
        ))}
    </>
  )
}
