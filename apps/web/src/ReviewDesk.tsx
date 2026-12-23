import { useEffect, useState, useRef } from 'react'
import { api, ApiError, money } from './client'
import { type Finding, explanations } from './Analysis'
import type { Run, View } from './Workspace'
import './review.css'

type Audit = {
  id: string
  actor: string
  action: 'approve' | 'reject' | 'defer' | 'restore'
  head_version: number
  created_at: string
  details: {
    reason: string
    payment_id?: string
    finding_id?: string
    expected_version: number
    target_version?: number
    order_id?: string
    evidence_ref?: string
    run_id?: string
    kind?: string
    retained_id?: string
  }
}
type Props = {
  run: Run
  view: 'review' | 'timeline'
  show: (v: View) => void
  finish: (v: number, msg: string, rerun: boolean) => void
}
const verbs = { approve: 'Approved', reject: 'Rejected', defer: 'Deferred', restore: 'Restored' }
type Data = { head: number; events: Audit[]; findings: Finding[]; complete: boolean }

async function pages<T>(path: string, signal: AbortSignal, headers?: (h: Headers) => void) {
  const items: T[] = []
  for (;;) {
    const part = await api<T[]>(path + '?limit=100&offset=' + items.length, signal, undefined, {
      headers,
    })
    items.push(...part)
    if (part.length < 100) return items
  }
}
function Snapshot({ run }: { run: Run }) {
  return (
    <div className="snapshot">
      <span className="micro">Version {run.request.version_no}</span>
      {run.observed_rows.map((r, i) => (
        <div key={i}>
          {'payment_id' in r
            ? r.payment_id + ' · ' + r.city + ' · ' + r.captured_at
            : 'city' in r
              ? r.city + ' · ' + r.captures + ' joined'
              : run.request.city}
          <strong>{money('amount_paise' in r ? r.amount_paise : r.total_paise)}</strong>
        </div>
      ))}
      {!run.observed_rows.length && <p>No linked payments</p>}
      <small>
        {run.omitted_count} omitted · {money(run.omitted_paise)}
      </small>
    </div>
  )
}
function Compare({ run, head }: { run: Run; head: number }) {
  const [left, from] = useState(0),
    [right, to] = useState(head)
  const [pair, set] = useState<Run[]>(),
    [busy, wait] = useState(false),
    [error, fail] = useState('')
  const task = useRef<AbortController | null>(null)
  useEffect(() => () => task.current?.abort(), [])
  async function compare() {
    const c = new AbortController()
    task.current = c
    wait(true)
    fail('')
    set(undefined)
    try {
      const rows = await Promise.all(
        [left, right].map((version_no) => api<Run>('runs', c.signal, { ...run.request, version_no })),
      )
      if (!c.signal.aborted) set(rows)
    } catch (e) {
      if (!c.signal.aborted) fail((e as Error).message)
    } finally {
      if (!c.signal.aborted) wait(false)
    }
  }
  const options = Array.from({ length: head + 1 }, (_, i) => (
    <option key={i} value={i}>
      Version {i}
    </option>
  ))
  return (
    <section className="reviewSheet">
      <h3>Compare versions</h3>
      <p>Run the same report on both snapshots. Each comparison saves two pinned runs.</p>
      <div className="reviewRow">
        <label>
          From
          <select
            disabled={busy}
            value={left}
            onChange={(e) => {
              from(+e.target.value)
              set(undefined)
            }}
          >
            {options}
          </select>
        </label>
        <label>
          To
          <select
            disabled={busy}
            value={right}
            onChange={(e) => {
              to(+e.target.value)
              set(undefined)
            }}
          >
            {options}
          </select>
        </label>
        <button className="ink compare" disabled={busy || left === right} onClick={compare}>
          {busy ? 'Comparing…' : 'Compare'}
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      {pair && (
        <div className="snapshots">
          {pair.map((r) => (
            <Snapshot key={r.id} run={r} />
          ))}
        </div>
      )}
    </section>
  )
}

function Proposal({ run, f, order }: { run: Run; f: Finding; order: string }) {
  const retry = f.kind === 'exact_retry',
    c = f.candidates.find((c) => c.order_id === order)
  const e = f.evidence,
    city = retry ? e.source_city : c?.city
  const delta =
    e.in_report && city && (!run.request.city || run.request.city === city)
      ? e.amount_paise * (retry ? -1 : 1)
      : 0
  const total = run.observed_rows[0]
  return (
    <div className="proposal">
      <div>
        <small>Source · {e.provider_ref}</small>
        <b>
          {f.payment_id} · {money(e.amount_paise)}
        </b>
        {e.effective_order_id || 'No order'} · {e.merchant}
      </div>
      <div>
        <small>Proposed change</small>
        <b>{retry ? 'Exclude ' + f.payment_id : c ? 'Link to ' + order : 'Select an order'}</b>
        {retry ? 'Keep ' + e.retained_id : c?.city}
      </div>
      {(retry || c) && (
        <div>
          <small>Report if approved</small>
          <b>{!delta ? 'No change' : (delta > 0 ? '+' : '−') + money(Math.abs(delta))}</b>
          {run.request.city && total && 'total_paise' in total
            ? money(total.total_paise) + ' → ' + money(total.total_paise + delta)
            : city}
        </div>
      )}
    </div>
  )
}

function Decision({ run, view, finish, data }: { data: Data } & Omit<Props, 'show'>) {
  const restore = view === 'timeline'
  const [id, pick] = useState(data.findings[0]?.id || ''),
    [order, choose] = useState(''),
    [action, decide] = useState(restore ? 'restore' : '')
  const [target, select] = useState(0),
    [reason, explain] = useState(''),
    [evidence, reference] = useState(''),
    [token, enter] = useState('')
  const [busy, wait] = useState(false),
    [error, fail] = useState(''),
    [stale, conflict] = useState(false)
  const last = useRef({ key: '', id: '' })
  const task = useRef<AbortController | null>(null)
  useEffect(() => () => task.current?.abort(), [])
  const f = data.findings.find((f) => f.id === id)
  const closed = data.events.find((e) => e.details.finding_id === id && e.action !== 'defer')
  const approve = action === 'approve',
    link = f?.kind === 'missing_link'
  const canApprove =
    data.complete && (f?.kind === 'exact_retry' || (link && f?.candidates.some((c) => c.feasible)))
  const valid =
    action && token.trim() && reason.trim() && (!approve || (evidence.trim() && (!link || order)))
  async function refreshHead() {
    const controller = new AbortController()
    task.current = controller
    wait(true)
    try {
      let version = run.request.version_no
      await api<Audit[]>(
        'datasets/' + run.request.dataset_id + '/history?limit=1',
        controller.signal,
        undefined,
        {
          headers: (h) => {
            version = Number(h.get('X-Head-Version'))
          },
        },
      )
      if (!controller.signal.aborted) finish(version, 'Refreshed the selected report', true)
    } catch (e) {
      if (!controller.signal.aborted) fail((e as Error).message)
    } finally {
      if (!controller.signal.aborted) wait(false)
    }
  }
  async function submit() {
    if (busy || !valid) return
    const path = restore
      ? 'datasets/' + run.request.dataset_id + '/restore'
      : 'runs/' + run.id + '/review'
    const body = {
      expected_version: run.request.version_no,
      reason: reason.trim(),
      ...(restore
        ? { target_version: target }
        : {
            action,
            finding_id: id,
            ...(approve && { evidence_ref: evidence.trim(), ...(link && { order_id: order }) }),
          }),
    }
    const key = JSON.stringify(body)
    if (key !== last.current.key) last.current = { key, id: crypto.randomUUID() }
    const controller = new AbortController()
    task.current = controller
    wait(true)
    fail('')
    try {
      const event = await api<Audit>(
        path,
        controller.signal,
        { ...body, request_id: last.current.id },
        { token: token.trim() },
      )
      if (controller.signal.aborted) return
      enter('')
      finish(
        event.head_version,
        verbs[event.action] + ' · Version ' + event.head_version + ' · ' + event.actor,
        approve || restore,
      )
    } catch (e) {
      if (controller.signal.aborted) return
      if (e instanceof ApiError && e.status === 409) conflict(true)
      fail((e as Error).message)
    } finally {
      if (!controller.signal.aborted) wait(false)
    }
  }
  if (!restore && !f) return <p role="status">No findings to review for this report.</p>
  return (
    <form
      className="reviewSheet decision"
      autoComplete="off"
      onSubmit={(e) => {
        e.preventDefault()
        void submit()
      }}
    >
      <fieldset disabled={busy}>
        <legend>{restore ? 'Restore an earlier version' : 'Review a finding'}</legend>
        {restore ? (
          <>
            <label>
              Restore from
              <select value={target} onChange={(e) => select(+e.target.value)}>
                {Array.from({ length: data.head }, (_, i) => (
                  <option key={i} value={i}>
                    Version {i}
                  </option>
                ))}
              </select>
            </label>
            <p>
              Copy version {target} into a new version {data.head + 1}. All previous versions stay
              available.
            </p>
          </>
        ) : (
          f && (
            <>
              <label>
                Finding
                <select
                  value={id}
                  disabled={stale}
                  onChange={(e) => {
                    pick(e.target.value)
                    choose('')
                    decide('')
                    explain('')
                    reference('')
                    fail('')
                  }}
                >
                  {data.findings.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.payment_id} · {explanations[item.kind] || item.kind}
                    </option>
                  ))}
                </select>
              </label>
              <Proposal run={run} f={f} order={order} />
            </>
          )
        )}
        {!restore && closed ? (
          <p role="status">
            {verbs[closed.action]} by {closed.actor}. This decision is final for this finding.
          </p>
        ) : (
          <>
            {!restore && (
              <div className="reviewRow">
                <label>
                  Decision
                  <select
                    disabled={stale}
                    required
                    value={action}
                    onChange={(e) => {
                      decide(e.target.value)
                      fail('')
                    }}
                  >
                    <option value="">Choose a decision</option>
                    <option value="approve" disabled={!canApprove}>
                      Approve
                    </option>
                    <option value="reject">Reject</option>
                    <option value="defer">Defer</option>
                  </select>
                </label>
                {approve && link && f && (
                  <label>
                    Order
                    <select required value={order} onChange={(e) => choose(e.target.value)}>
                      <option value="">Choose an order</option>
                      {f.candidates.map((c) => (
                        <option key={c.order_id} disabled={!c.feasible} value={c.order_id}>
                          {c.order_id} · {c.city}
                          {!c.feasible ? ' · unavailable' : ''}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {approve && (
                  <label>
                    Evidence reference
                    <input
                      required
                      maxLength={500}
                      placeholder="Synthetic receipt ID"
                      value={evidence}
                      onChange={(e) => reference(e.target.value)}
                    />
                  </label>
                )}
              </div>
            )}
            {!restore && !canApprove && (
              <p>This finding needs investigation. Only reject or defer is available.</p>
            )}
            {action && !restore && (
              <p>
                {approve
                  ? 'Approval creates version ' + (data.head + 1) + '.'
                  : action === 'defer'
                    ? 'Leave this finding open for later. The version stays the same.'
                    : 'Close this finding without changing the report.'}
              </p>
            )}
            <label>
              Reason
              <input
                required
                maxLength={500}
                placeholder="What did you verify?"
                value={reason}
                onChange={(e) => explain(e.target.value)}
              />
            </label>
            <div className="reviewRow">
              <label>
                Reviewer token
                <input
                  type="password"
                  required
                  autoComplete="off"
                  value={token}
                  onChange={(e) => enter(e.target.value)}
                />
              </label>
              <button className="ink sendDecision" disabled={busy || stale || !valid}>
                {busy
                  ? 'Saving…'
                  : restore
                    ? 'Restore as v' + (data.head + 1)
                    : approve
                      ? 'Approve change'
                      : action === 'reject'
                        ? 'Reject finding'
                        : action === 'defer'
                          ? 'Defer finding'
                          : 'Save decision'}
              </button>
            </div>
            <small>Local reviewer · Expected parent v{data.head} · Token held in memory only</small>
            {error && (
              <p role="alert">
                {error}{' '}
                {stale && (
                  <button className="link" type="button" onClick={refreshHead}>
                    Reload latest report
                  </button>
                )}
              </p>
            )}
          </>
        )}
      </fieldset>
    </form>
  )
}

export function ReviewDesk({ run, view, show, finish }: Props) {
  const [data, set] = useState<Data>(),
    [error, fail] = useState(''),
    [attempt, retry] = useState(0)
  const title = useRef<HTMLHeadingElement>(null)
  const review = view === 'review'
  useEffect(() => {
    const task = new AbortController()
    title.current?.focus({ preventScroll: true })
    document.getElementById('reports')?.scrollIntoView()
    async function load() {
      let head = run.request.version_no
      const events = await pages<Audit>(
        'datasets/' + run.request.dataset_id + '/history',
        task.signal,
        (h) => {
          head = Number(h.get('X-Head-Version'))
        },
      )
      const base = 'runs/' + run.id
      const analyze = review && head === run.request.version_no
      const proof = analyze ? await api<{ state: string }>(base + '/scenarios', task.signal, {}) : null
      const findings = analyze ? await pages<Finding>(base + '/findings', task.signal) : []
      if (!task.signal.aborted) set({ head, events, findings, complete: proof?.state === 'complete' })
    }
    load().catch((e) => {
      if (!task.signal.aborted) fail(e.message)
    })
    return () => task.abort()
  }, [run, review, attempt])
  const { request: q } = run
  return (
    <div className="desk">
      <div className="micro">
        {q.template} · Version {q.version_no} · {q.city || q.merchant || 'All cities'}
      </div>
      <h2 ref={title} tabIndex={-1}>
        {review ? 'Review proposals' : 'Version timeline'}
      </h2>
      <div className="deskBar">
        <button className="link" onClick={() => show('results')}>
          ← Back to report
        </button>
        <span>
          {q.start_utc.slice(0, 10)} – {q.end_utc.slice(0, 10)} UTC
        </span>
        <button className="link" onClick={() => show(review ? 'timeline' : 'review')}>
          {review ? 'Timeline' : 'Review proposals'}
        </button>
      </div>
      {error ? (
        <p role="alert">
          {error}{' '}
          <button
            className="link"
            onClick={() => {
              fail('')
              retry((n) => n + 1)
            }}
          >
            Retry
          </button>
        </p>
      ) : !data ? (
        <p role="status">Reading current evidence…</p>
      ) : data.head !== q.version_no ? (
        <p role="alert">
          This report is pinned to v{q.version_no}.{' '}
          <button className="link" onClick={() => finish(data.head, 'Latest version loaded', true)}>
            Load latest v{data.head}
          </button>
        </p>
      ) : (
        <>
          {!review && data.head > 0 && <Compare run={run} head={data.head} />}
          {!review && (
            <section className="reviewSheet">
              <h3>Decision history</h3>
              <ol className="audit">
                {data.events.map((e) => (
                  <li key={e.id}>
                    <b>
                      v{e.head_version} · {verbs[e.action]}{' '}
                      {e.action === 'restore' ? 'v' + e.details.target_version : e.details.payment_id}
                      {e.details.order_id
                        ? ' → ' + e.details.order_id
                        : e.action === 'approve'
                          ? ' · excluded retry'
                          : ''}
                    </b>
                    <small>
                      {e.actor} · {new Date(e.created_at).toISOString().replace('T', ' ').slice(0, 19)}{' '}
                      UTC
                    </small>
                    <div>
                      {e.details.reason}
                      {e.details.evidence_ref && ' · ' + e.details.evidence_ref}
                    </div>
                    {e.details.run_id && (
                      <a href={'/api/v1/runs/' + e.details.run_id}>
                        Original run · v{e.details.expected_version} ↗
                      </a>
                    )}
                  </li>
                ))}
                <li>
                  <b>v0 · Original import</b>
                  <div>Source rows preserved</div>
                </li>
              </ol>
            </section>
          )}
          {(review || data.head > 0) && <Decision {...{ data, run, view, finish }} />}
        </>
      )}
    </div>
  )
}
