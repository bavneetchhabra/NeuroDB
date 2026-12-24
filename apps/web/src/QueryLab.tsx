import { useEffect, useRef, useState } from 'react'
import type { Run } from './Workspace'
import { api } from './client'
import './lab.css'

type Stats = { median_ms: number; p95_ms: number; n: number }
type Pair = { a: Stats; b: Stats }
type Plan = {
  features: {
    total_cost: number
    nodes: number
    depth: number
    scans: number
    joins: number
    sorts: number
  }
}
type Metrics = {
  phase?: string
  completed?: number
  cancel_requested?: boolean
  error?: string
  decision?: string
  gain_pct?: number
  write_loss_pct?: number
  index_bytes: number
  build_ms: number
  write_batch: number
  reads: Pair
  writes: Pair
  placebo: Pair
  result_rows: number
  equal: boolean
  plans: { a: Plan; b: Plan }
}
type Job = {
  id: string
  state: 'queued' | 'running' | 'complete' | 'cancelled' | 'failed'
  metrics: Metrics
}
const recent = new Map<string, Job>()
const ms = (n: number) => n.toFixed(3) + ' ms'
function change(value: number, positive: string, negative: string) {
  return Math.abs(value) < 0.05
    ? 'Within 0.05%'
    : Math.abs(value).toFixed(1) + '% ' + (value > 0 ? positive : negative)
}
function Results({ m }: { m: Metrics }) {
  const { a, b } = m.reads
  const max = Math.max(a.median_ms, b.median_ms)
  return (
    <section className="results labResults" aria-label="Measured results">
      <div className="resultHead">
        <span className="micro">Warm client elapsed · {a.n} pairs</span>
        <strong>{m.decision}</strong>
      </div>
      <h3>{m.gain_pct === undefined ? 'Inconclusive' : change(m.gain_pct, 'faster', 'slower')}</h3>
      <p>
        {m.equal
          ? 'Result rows match, including repeats (' +
            m.result_rows +
            (m.result_rows === 1 ? ' row).' : ' rows).')
          : 'Equality unverified.'}{' '}
        Two warm-ups excluded per side.
      </p>
      {[a, b].map((stats, i) => (
        <div className="labBar" key={i}>
          <span>{i ? 'B · Index' : 'A · Baseline'}</span>
          <span aria-hidden="true">
            <i style={{ width: (100 * stats.median_ms) / max + '%' }} />
          </span>
          <b>{ms(stats.median_ms)}</b>
        </div>
      ))}
      <table>
        <caption>Median read time above. Other measurements below.</caption>
        <thead>
          <tr>
            <th>Measure</th>
            <th>A</th>
            <th>B</th>
          </tr>
        </thead>
        <tbody>
          {(
            [
              ['Read p95', a.p95_ms, b.p95_ms],
              ['Write median', m.writes.a.median_ms, m.writes.b.median_ms],
              ['Placebo A/A', m.placebo.a.median_ms, m.placebo.b.median_ms],
            ] as const
          ).map(([label, left, right]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>{ms(left)}</td>
              <td>{ms(right)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        {m.write_batch} inserts per batch ·{' '}
        {m.write_loss_pct === undefined ? 'inconclusive' : change(m.write_loss_pct, 'slower', 'faster')}{' '}
        writes
      </p>
      <p>
        {m.index_bytes.toLocaleString()} bytes added · {ms(m.build_ms)} to build
      </p>
      <details>
        <summary>Plans and decision criteria</summary>
        <p>
          Consider the index for equal results, at least 10% median gain, at most 5% p95 loss, 15% write
          slowdown and 50 MiB added storage. Timings can vary. The placebo compares two baseline copies.
        </p>
        {[m.plans.a, m.plans.b].map(({ features: f }, i) => (
          <p key={i}>
            <b>{i ? 'B' : 'A'}</b> · {f.total_cost} cost units · {f.nodes} nodes · depth {f.depth} ·{' '}
            {f.scans} scans · {f.joins} joins · {f.sorts} sorts
          </p>
        ))}
        <details>
          <summary>Full plans and paired samples</summary>
          <pre tabIndex={0}>{JSON.stringify(m, null, 2)}</pre>
        </details>
      </details>
    </section>
  )
}

export function QueryLab({ run, name, back }: { run: Run; name: string; back: () => void }) {
  const [job, setJob] = useState<Job | undefined>(() => recent.get(run.id))
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [retry, refresh] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)
  const request = run.request
  const ledger = request.template === 'Q3'
  const variant = ledger ? 'idx_merchant_time' : 'idx_capture_time'
  const active = job?.state === 'queued' || job?.state === 'running'
  const remember = (next: Job) => {
    recent.set(run.id, next)
    setJob(next)
  }
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    document.getElementById('reports')?.scrollIntoView()
  }, [])
  useEffect(() => {
    if (!job || !active || pending) return
    const controller = new AbortController()
    const id = job.id
    const timer = setTimeout(async () => {
      try {
        const next = await api<Job>('benchmarks/' + id, controller.signal)
        if (!controller.signal.aborted) remember(next)
      } catch (e) {
        if (!controller.signal.aborted) setError((e as Error).message)
      }
    }, 350)
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [job, active, pending, retry])
  async function submit() {
    if (pending || !token.trim()) return
    setPending(true)
    setError('')
    try {
      const path = active ? 'benchmarks/' + job!.id + '/cancel' : 'runs/' + run.id + '/benchmarks'
      remember(
        await api<Job>(path, new AbortController().signal, active ? {} : { variant }, {
          token: token.trim(),
        }),
      )
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setPending(false)
    }
  }
  const stopping = active && job?.metrics.cancel_requested
  return (
    <div className="lab">
      <div className="resultHead">
        <div className="micro">
          QueryMind / {request.template} · v{request.version_no}
        </div>
        <button className="link" onClick={back}>
          Back to report
        </button>
      </div>
      <h2 tabIndex={-1} ref={heading}>
        Index laboratory
      </h2>
      <p>
        {name} · {request.city || request.merchant || 'All cities'} · {request.start_utc.slice(0, 10)} to{' '}
        {request.end_utc.slice(0, 10)} UTC, end excluded
      </p>
      <div className="labVariant">
        <b>Capture index</b> <code>dataset_id, {ledger ? 'merchant, ' : ''}captured_at</code>
      </div>
      <p>
        Two isolated copies. No changes to your dataset.{' '}
        {name.startsWith('Synthetic ·')
          ? ''
          : 'Teaching fixture only. Select a generated dataset for timing trials.'}
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <label>
          Operator token
          <input
            type="password"
            required
            autoComplete="off"
            value={token}
            onChange={(e) => setToken(e.target.value)}
          />
        </label>
        <button className="ink" disabled={pending || stopping || !token.trim()}>
          {pending
            ? 'Sending…'
            : stopping
              ? 'Stopping…'
              : active
                ? 'Cancel trial'
                : job
                  ? 'Run again'
                  : 'Start trial'}
        </button>
      </form>
      {error && (
        <p role="alert">
          {error}{' '}
          {active && (
            <button
              className="link"
              onClick={() => {
                refresh(retry + 1)
                setError('')
              }}
            >
              Refresh
            </button>
          )}
        </p>
      )}
      <div role="status">
        {!job ? (
          'Ready for 30 alternating pairs.'
        ) : active ? (
          <>
            {job.state} · {job.metrics.phase || 'Waiting for worker'}{' '}
            {['reads', 'writes', 'placebo'].includes(job.metrics.phase || '') && (
              <>
                {job.metrics.completed} / 30
                <progress aria-label="Completed pairs" max={30} value={job.metrics.completed} />
              </>
            )}
          </>
        ) : job.state === 'complete' ? (
          'Trial complete'
        ) : (
          job.state + ' · ' + (job.metrics.error || 'No recommendation').replaceAll('_', ' ')
        )}
      </div>
      {job?.state === 'complete' && <Results m={job.metrics} />}
    </div>
  )
}
