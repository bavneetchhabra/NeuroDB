import { useState } from 'react'
import { downloadJSON, validationTimings } from './Explanations'
import type { Metrics } from './QueryLab'

export type Node = {
  'Node Type': string
  'Plan Rows': number
  'Actual Rows'?: number
  'Actual Loops'?: number
  'Total Cost': number
  'Actual Total Time'?: number
  'Index Name'?: string
  'Relation Name'?: string
  'Shared Hit Blocks'?: number
  'Shared Read Blocks'?: number
  Plans?: Node[]
}
export type Trace = { Plan: Node; 'Planning Time': number; 'Execution Time': number }
const duration = (x: number) => x.toFixed(3) + ' ms'
function describe(node: Node) {
  const kind = node['Node Type']
  if (kind.includes('Index Only'))
    return 'Reads indexed values. Visibility checks can still require the table.'
  if (kind.includes('Bitmap Heap')) return 'Visits the table pages marked by the bitmap.'
  if (kind.includes('Bitmap Index'))
    return 'Marks candidate row locations before fetching table pages.'
  if (kind.includes('Index Scan')) return 'Uses an index to locate matching table rows.'
  if (kind.includes('Seq Scan'))
    return 'Checks rows across the relation. Reading many nearby rows this way can cost less than repeated index lookups.'
  if (kind.includes('Hash Join'))
    return 'Builds a hash table from one input and probes it with the other.'
  if (kind.includes('Merge Join')) return 'Walks two sorted inputs to find matching keys.'
  if (kind.includes('Nested Loop')) return 'Checks the inner input for each outer row.'
  if (kind.includes('Sort')) return 'Reorders rows by the requested keys.'
  if (kind.includes('Aggregate'))
    return 'Combines input rows into group totals or a single summary.'
  if (kind === 'Hash') return 'Builds a lookup table for its parent join.'
  return 'Processes the output of the indented operations below. Inspect cost and row estimates together.'
}
function Tree({ node }: { node: Node }) {
  const [active, focus] = useState(false)
  return (
    <li>
      <button aria-expanded={active} onClick={() => focus(!active)}>
        <b>{node['Node Type']}</b> {node['Relation Name'] || node['Index Name']}
        <small>
          {node['Plan Rows']} estimated rows{' '}
          {node['Actual Rows'] != null
            ? ' · ' + node['Actual Rows'] + ' actual × ' + node['Actual Loops'] + ' loops'
            : ''}
        </small>
      </button>
      {active && (
        <p>
          {describe(node)} {node['Index Name']} · {node['Total Cost']} cost units
          {node['Actual Total Time'] != null && (
            <>
              {' '}
              · {duration(node['Actual Total Time'])} per loop · {node['Shared Hit Blocks'] ?? 0}{' '}
              shared hits · {node['Shared Read Blocks'] ?? 0} shared reads
            </>
          )}
        </p>
      )}
      {node.Plans && (
        <ul>
          {node.Plans.map((child, i) => (
            <Tree key={i} node={child} />
          ))}
        </ul>
      )}
    </li>
  )
}
function Plans({ m }: { m: Metrics }) {
  const [side, choose] = useState<'a' | 'b'>('b'),
    [actual, toggle] = useState(true)
  const plan = m.plans[side],
    trace = plan.instrumented
  return (
    <>
      <h4>Execution plan</h4>
      <div className="tools">
        {(['a', 'b'] as const).map((k) => (
          <button key={k} aria-pressed={side === k} onClick={() => choose(k)}>
            {k === 'a' ? 'Baseline plan' : 'Indexed plan'}
          </button>
        ))}
      </div>
      <div className="tools">
        <button aria-pressed={!actual} onClick={() => toggle(false)}>
          EXPLAIN
        </button>
        <button aria-pressed={actual} onClick={() => toggle(true)}>
          ANALYZE + BUFFERS
        </button>
      </div>
      <p>
        {actual
          ? 'Planning ' +
            duration(trace['Planning Time']) +
            ' · Execution ' +
            duration(trace['Execution Time']) +
            ' · Separate instrumented execution.'
          : 'Planner cost is expressed in relative units.'}{' '}
        Select an operation for details. Child rows feed their parent.
      </p>
      <ul className="planTree">
        <Tree key={side + actual} node={actual ? trace.Plan : plan.estimate} />
      </ul>
    </>
  )
}
function stats(values: number[]) {
  const mean = values.reduce((a, b) => a + b, 0) / values.length
  return [
    mean,
    Math.min(...values),
    Math.max(...values),
    Math.sqrt(values.reduce((a, b) => a + (b - mean) ** 2, 0) / values.length),
  ]
}
function Chart({ m }: { m: Metrics }) {
  const [mode, show] = useState('Trials'),
    [point, select] = useState(0)
  const pairs = m.reads.pairs,
    left = pairs.map((p) => p.a),
    right = pairs.map((p) => p.b)
  const prediction = mode === 'Runtime model',
    distribution = mode === 'Distribution',
    storage = mode === 'Storage',
    tail = mode === 'P50 / P95'
  const maxTime = Math.max(...left, ...right)
  const bins = (arr: number[]) =>
    Array.from(
      { length: 8 },
      (_, i) => arr.filter((n) => Math.min(7, Math.floor((n * 8) / maxTime)) === i).length,
    )
  const data = prediction
    ? [validationTimings!.map((x) => x.milliseconds!), validationTimings!.map((x) => x.actual!)]
    : distribution
      ? [bins(left), bins(right)]
      : storage
        ? [[0], [m.index_bytes]]
        : tail
          ? [m.reads.a, m.reads.b].map((x) => [x.median_ms, x.p95_ms])
          : [left, right]
  const n = data[0].length,
    max = Math.max(...data.flat(), 0.00001)
  const x = (i: number) => 12 + ((i + 0.5) * 552) / n,
    y = (v: number) => 164 - (146 * v) / max
  const unit = (v: number) =>
    storage ? v.toLocaleString() + ' bytes' : distribution ? v + ' trials' : duration(v)
  const name = (i: number) =>
    prediction
      ? 'Example ' + (i + 1)
      : distribution
        ? duration((i * maxTime) / 8) + ' – ' + duration(((i + 1) * maxTime) / 8)
        : storage
          ? 'Added storage'
          : tail
            ? ['P50', 'P95'][i]
            : 'Trial ' + (i + 1) + ' · ' + pairs[i].order
  const labels = prediction ? ['Predicted', 'Measured'] : ['Baseline', 'Indexed']
  const line = prediction || mode === 'Trials'
  return (
    <>
      <h4>Explore measurements</h4>
      <div className="tools">
        {[
          'Trials',
          'P50 / P95',
          'Distribution',
          'Storage',
          ...(validationTimings ? ['Runtime model'] : []),
        ].map((k) => (
          <button
            key={k}
            aria-pressed={mode === k}
            onClick={() => {
              select(0)
              show(k)
            }}
          >
            {k}
          </button>
        ))}
      </div>
      {prediction && (
        <p>
          Offline XGBoost · {n} synthetic validation examples. Predictions use pre-execution
          estimates. These examples are independent of the selected benchmark.
        </p>
      )}
      {!validationTimings && <p>Model comparison requires a local explanation export.</p>}
      <p>
        {distribution
          ? 'Trial counts in eight equal latency bins. '
          : storage
            ? 'Only the proposed index adds storage. '
            : ''}
        Scale 0 – {unit(max)}
      </p>
      <svg
        className="trialPlot"
        viewBox="0 0 576 180"
        role="img"
        aria-label={mode + ' comparison. Use the slider below to read individual values.'}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect()
          select(
            Math.max(
              0,
              Math.min(
                n - 1,
                Math.floor(((((e.clientX - box.left) / box.width) * 576 - 12) * n) / 552),
              ),
            ),
          )
        }}
      >
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <path
            key={f}
            d={'M12 ' + y(max * f) + 'h552'}
            stroke="#c7cede"
            strokeDasharray={f ? '3 4' : undefined}
          />
        ))}
        {data.map((vals, k) => (
          <g key={k} color={k ? '#ae4324' : '#105481'}>
            {line && (
              <polyline
                points={vals.map((v, i) => x(i) + ',' + y(v)).join(' ')}
                stroke="currentColor"
                strokeWidth="2"
                fill="none"
                strokeDasharray={k ? '6 3' : undefined}
              />
            )}
            {vals.map((v, i) =>
              line ? (
                <circle key={i} cx={x(i)} cy={y(v)} r={i === point ? 5 : 2} fill="currentColor" />
              ) : (
                <rect
                  key={i}
                  x={x(i) + (k ? 2 : -145 / n - 2)}
                  y={y(v)}
                  width={145 / n}
                  height={164 - y(v)}
                  rx="2"
                  fill="currentColor"
                />
              ),
            )}
          </g>
        ))}
        <path d={'M' + x(point) + ' 8v158'} stroke="#192544" opacity=".6" />
      </svg>
      {n > 1 && (
        <input
          type="range"
          aria-label="Inspect measurement"
          min={0}
          max={n - 1}
          value={point}
          onChange={(e) => select(+e.target.value)}
        />
      )}
      <p>
        <b>{name(point)}</b>
      </p>
      <div className="tools">
        {data.map((v, i) => (
          <span key={i}>
            <i style={{ borderTop: i ? '3px dashed #ae4324' : '3px solid #105481' }} />
            {labels[i]} · {unit(v[point])}
          </span>
        ))}
      </div>
    </>
  )
}
function nodes(root: Node): Node[] {
  return [root, ...(root.Plans ?? []).flatMap(nodes)]
}

export function Performance({ m }: { m: Metrics }) {
  const a = stats(m.reads.pairs.map((p) => p.a)),
    b = stats(m.reads.pairs.map((p) => p.b))
  const ratio = m.reads.a.median_ms / m.reads.b.median_ms
  const delta = m.reads.a.median_ms - m.reads.b.median_ms
  const index = m.index_sql?.split(' ')[2]
  const scan = nodes(m.plans.b.instrumented.Plan)
  const used = scan.find((o) => o['Index Name'] === index && index)
  const seq = scan.find(
    (o) => o['Node Type'].includes('Seq Scan') && o['Relation Name'] === 'capture',
  )
  const placebo = Math.abs(1 - m.placebo.b.median_ms / m.placebo.a.median_ms) * 100
  return (
    <div className="studio performance">
      <div className="tools">
        <button onClick={() => downloadJSON('neurodb-benchmark', m)}>
          Download benchmark JSON
        </button>
      </div>
      <h4>
        {ratio.toFixed(2)}× speedup ·{' '}
        {delta < 0 ? 'Read regression' : delta > 0 ? 'Lower median' : 'No change'}
      </h4>
      <table>
        <caption>
          Warm <abbr title="Elapsed client time to execute and fetch all rows">latency</abbr> ·
          population statistics
        </caption>
        <thead>
          <tr>
            <th>Read</th>
            <th>Baseline</th>
            <th>Indexed</th>
          </tr>
        </thead>
        <tbody>
          {['Mean', 'Minimum', 'Maximum', 'Std. dev.'].map((label, i) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{duration(a[i])}</td>
              <td>{duration(b[i])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h4>What changed</h4>
      <p>
        {used
          ? 'The instrumented plan used ' + index + ' via ' + used['Node Type'] + '.'
          : seq
            ? 'PostgreSQL kept a sequential capture scan. The planner estimated this path to be cheaper for this workload.'
            : 'The instrumented plan did not use the proposed index. Other access paths remained available.'}{' '}
        {m.counts.capture.toLocaleString()} captures · {m.result_rows} result rows.{' '}
        {m.counts.capture < 1000
          ? 'With so few captures, fixed client and planning costs can dominate.'
          : ''}
      </p>
      <p>
        {delta > 0
          ? 'At the measured median saving, about ' +
            Math.ceil(m.build_ms / delta).toLocaleString() +
            ' identical reads would offset build time alone.'
          : 'No median savings to recover build time.'}{' '}
        Storage and writes also matter.{' '}
        {m.write_loss_pct != null && m.write_loss_pct > 15 ? 'Write slowdown exceeded 15%. ' : ''}
        {m.p95_loss_pct != null && m.p95_loss_pct > 5 ? 'P95 loss exceeded 5%. ' : ''}
        {m.gain_pct != null && m.gain_pct < 10 ? 'Read gain missed the 10% threshold. ' : ''}
        {m.index_bytes > 50 * 1024 ** 2 ? 'Index exceeds 50 MiB. ' : ''}Baseline copy medians
        differed by {placebo.toFixed(2)}%.{' '}
        {placebo >= Math.abs(m.gain_pct ?? 0)
          ? 'The measured change is within the placebo gap. Treat the effect as inconclusive.'
          : ''}
      </p>
      <Chart m={m} />
      <Plans m={m} />
      <h4>Query and index</h4>
      <pre tabIndex={0}>{m.query}</pre>
      <pre tabIndex={0}>{m.index_sql}</pre>
      <p>Parameters · {JSON.stringify(m.parameters)}</p>
      <p>
        Warm runs alternate AB and BA. Buffer reuse, scheduling and concurrent load affect timings.
        Planner costs have no fixed conversion to milliseconds.
      </p>
    </div>
  )
}
