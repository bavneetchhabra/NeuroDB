import { Tour } from './Tour'
import { ImportDesk } from './ImportDesk'
import { QueryLab } from './QueryLab'
import { Research } from './Research'
import { ReviewDesk } from './ReviewDesk'
import { Challenge } from './Challenge'
import { api, money } from './client'
import { Analysis } from './Analysis'
import { useEffect, useRef, useState } from 'react'

export const reports = [
  { id: 'Q1', title: 'City total' },
  { id: 'Q2', title: 'By city' },
  { id: 'Q3', title: 'Merchant ledger' },
] as const
export type Template = (typeof reports)[number]['id']
type Dataset = { id: string; name: string; version_no: number }
type Catalog = {
  imported?: boolean
  first_day?: string
  until_day?: string
  cities: string[]
  merchants: string[]
  sql: Record<Template, string>
}
type Total = { total_paise: number }
type Group = Total & { city: string; captures: number }
type Payment = { city: string; payment_id: string; amount_paise: number; captured_at: string }
export type Run = {
  id: string
  request: {
    dataset_id: string
    start_utc: string
    end_utc: string
    template: Template
    city?: string
    merchant?: string
    version_no: number
  }
  observed_rows: Array<Total | Group | Payment>
  original_total_paise?: number
  omitted_count: number
  omitted_paise: number
  model_versions?: { pair_ranker?: string; isolation_forest?: string }
  compatibility?: import('./Compatibility').CompatibilityReport
  warnings: string[]
}
export type View = 'results' | 'sql' | 'review' | 'timeline' | 'challenge' | 'research' | 'lab'
type Props = {
  template: Template
  select: (t: Template) => void
  view: View
  show: (s: View) => void
  active: boolean
  activate: (s: boolean) => void
}

function Results({ run }: { run: Run }) {
  const { request, observed_rows: rows, omitted_count: count } = run
  const ledger = request.template === 'Q3'
  return (
    <div className="results">
      <div className="resultHead">
        <strong>
          {request.version_no ? 'Approved' : 'Observed'} · Version {request.version_no}
        </strong>
        <a href={'/api/v1/runs/' + run.id} title="Open saved result as JSON">
          Run {run.id.slice(0, 8)} ↗
        </a>
      </div>
      {request.template === 'Q1' ? (
        <div className="amount">
          {run.original_total_paise != null && (
            <p>
              Original v0 · {money(run.original_total_paise)} → Approved v{request.version_no} ·{' '}
              {money((rows[0] as Total).total_paise)}
            </p>
          )}
          <span>Joined total for {request.city}</span>
          <strong>{money((rows[0] as Total).total_paise)}</strong>
          {(rows[0] as Total).total_paise === 0 && <p>No linked payments for these filters.</p>}
        </div>
      ) : rows.length === 0 ? (
        <p>No linked payments for these filters.</p>
      ) : (
        <div className="tableBox" tabIndex={0} role="region" aria-label="Observed rows">
          <table className={ledger ? 'ledger' : undefined}>
            <thead>
              <tr>
                {(ledger
                  ? ['Payment', 'Captured (UTC)', 'City', 'Amount']
                  : ['City', 'Captures', 'Joined total']
                ).map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) =>
                'payment_id' in row ? (
                  <tr key={row.payment_id}>
                    <td>{row.payment_id}</td>
                    <td>{row.captured_at.replace('T', ' ').replace('Z', '')}</td>
                    <td>{row.city}</td>
                    <td>{money(row.amount_paise)}</td>
                  </tr>
                ) : 'city' in row ? (
                  <tr key={row.city}>
                    <td>{row.city}</td>
                    <td>{row.captures}</td>
                    <td>{money(row.total_paise)}</td>
                  </tr>
                ) : null,
              )}
            </tbody>
          </table>
        </div>
      )}
      <div className="omitted">
        <strong>
          {count} {count === 1 ? 'capture' : 'captures'} omitted from the join
        </strong>
        <strong>{money(run.omitted_paise)}</strong>
        <p>
          {run.warnings[0] ||
            (ledger
              ? 'Unlinked payments for this merchant.'
              : 'Unlinked payments across all cities.')}
        </p>
      </div>
    </div>
  )
}

function Report({
  dataset,
  template,
  view,
  show,
  advance,
}: { dataset: Dataset; advance: (version: number) => void } & Pick<
  Props,
  'template' | 'view' | 'show'
>) {
  const [catalog, setCatalog] = useState<Catalog>()
  const [city, setCity] = useState('')
  const [merchant, setMerchant] = useState('')
  const [from, start] = useState('2026-11-12'),
    [to, end] = useState('2026-11-13')
  const [run, save] = useState<Run>()
  const [notice, notify] = useState('')
  const [pending, busy] = useState(false),
    [error, fail] = useState('')
  const [revision, refresh] = useState(0)
  const task = useRef<AbortController | null>(null)
  const one = template === 'Q1',
    ledger = template === 'Q3'
  const choices = one ? catalog?.cities : catalog?.merchants
  const supported = !!catalog && (!(one || ledger) || !!choices?.length)
  const days = (Date.parse(to) - Date.parse(from)) / 86400000
  const valid = days > 0 && days <= 31
  function clear() {
    notify('')
    task.current?.abort()
    save(undefined)
    fail('')
    busy(false)
  }
  async function example() {
    if (!run) return
    const controller = new AbortController()
    task.current?.abort()
    task.current = controller
    busy(true)
    try {
      const item = await api<{ first: string; until: string; payment: string; issue: string }>(
        'runs/' + run.id + '/example',
        controller.signal,
      )
      if (controller.signal.aborted) return
      start(item.first)
      end(item.until)
      await analyze(
        dataset.version_no,
        'Verified ' +
          item.issue.replaceAll('_', ' ') +
          ' on ' +
          item.payment +
          '. Choose Analyze payments to inspect the evidence.',
        item,
      )
    } catch (e) {
      if (!controller.signal.aborted) {
        notify((e as Error).message)
        busy(false)
      }
    }
  }
  async function analyze(
    version = dataset.version_no,
    message = '',
    window?: { first: string; until: string },
  ) {
    const selected = one ? city : merchant
    clear()
    notify(message)
    if (!valid || ((one || ledger) && !selected)) return
    const controller = new AbortController()
    task.current = controller
    busy(true)
    try {
      const result = await api<Run>('runs', controller.signal, {
        dataset_id: dataset.id,
        version_no: version,
        template,
        start_utc: (window?.first ?? from) + 'T00:00:00Z',
        end_utc: (window?.until ?? to) + 'T00:00:00Z',
        ...(one ? { city: selected } : ledger ? { merchant: selected } : {}),
      })
      if (!controller.signal.aborted) save(result)
    } catch (e) {
      if (!controller.signal.aborted) fail((e as Error).message)
    } finally {
      if (!controller.signal.aborted) busy(false)
    }
  }
  useEffect(() => {
    const controller = new AbortController()
    fail('')
    api<Catalog>('runs?dataset_id=' + dataset.id, controller.signal)
      .then((data) => {
        if (controller.signal.aborted) return
        if (data.imported && data.first_day && data.until_day) {
          start(data.first_day)
          end(data.until_day)
        }
        setCatalog(data)
        setCity(data.cities[0] || '')
        setMerchant(data.merchants[0] || '')
      })
      .catch((e) => {
        if (!controller.signal.aborted) fail(e.message)
      })
    return () => controller.abort()
  }, [dataset.id, revision])
  useEffect(() => {
    if (catalog) void analyze()
    return () => task.current?.abort()
    // Filters are drafts until submission. Template changes run immediately.
  }, [template, catalog])

  if (!catalog)
    return error ? (
      <p role="alert">
        {error}{' '}
        <button className="link" onClick={() => refresh(revision + 1)}>
          Retry
        </button>
      </p>
    ) : (
      <p role="status">Loading report filters…</p>
    )

  function back() {
    show('results')
    document.getElementById('reports')?.focus()
  }
  if (view === 'research') return <Research back={back} />
  if (view === 'lab' || view === 'challenge' || view === 'review' || view === 'timeline') {
    if (run?.request.template === template) {
      if (view === 'lab') return <QueryLab key={run.id} run={run} name={dataset.name} back={back} />
      if (view === 'challenge')
        return (
          <>
            <div>
              {catalog.imported && (
                <p>
                  Imported case · All receipt answers are hypothetical. The first feasible order by
                  ID is used for your choice. Try another order after selection.
                </p>
              )}
            </div>
            <Challenge imported={catalog.imported} key={run.id} run={run} exit={back} />
          </>
        )
      return (
        <ReviewDesk
          key={run.id + view}
          run={run}
          view={view}
          show={show}
          finish={(version, message, rerun) => {
            back()
            advance(version)
            if (rerun || version !== run.request.version_no) void analyze(version, message)
            else notify(message)
          }}
        />
      )
    }
    if (pending) return <p role="status">Opening the report…</p>
    return (
      <>
        {error ? <p role="alert">{error}</p> : <p>Run a report to open this view.</p>}
        {valid && supported && (
          <button className="link" onClick={() => void analyze()}>
            {error ? 'Retry' : 'Run report'}
          </button>
        )}{' '}
        <button className="link" onClick={back}>
          Back to report
        </button>
      </>
    )
  }
  return (
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          show('results')
          void analyze()
        }}
      >
        {(one || ledger) && (
          <label>
            {one ? 'City' : 'Merchant'}
            <select
              value={one ? city : merchant}
              onChange={(e) => {
                clear()
                ;(one ? setCity : setMerchant)(e.target.value)
              }}
            >
              {choices!.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
        )}
        <label>
          From · UTC
          <input
            type="date"
            required
            value={from}
            onChange={(e) => {
              clear()
              start(e.target.value)
            }}
          />
        </label>
        <label>
          Until · exclusive
          <input
            type="date"
            required
            value={to}
            onChange={(e) => {
              clear()
              end(e.target.value)
            }}
          />
        </label>
        <button className="ink" disabled={!valid || pending || !supported}>
          {pending ? 'Running…' : 'Run report'}
        </button>
      </form>
      {!valid && <p role="alert">Choose an end date 1 to 31 days after the start.</p>}
      {!supported && (
        <p role="status">
          This dataset has no available {one ? 'cities' : 'merchants'} for this report.
        </p>
      )}
      {one && run && !dataset.name.startsWith('Campus Store') && (
        <button
          className="link"
          disabled={pending || !valid}
          onClick={() => {
            show('results')
            void example()
          }}
        >
          Load interesting example
        </button>
      )}
      <div className="views">
        <button aria-pressed={view === 'results'} onClick={() => show('results')}>
          Results
        </button>
        {one && run?.request.template === 'Q1' && (
          <button
            className="startGame"
            onClick={() => {
              show('challenge')
            }}
          >
            Challenge
          </button>
        )}
        {run?.request.template === template && (
          <>
            <button onClick={() => show('review')}>Review</button>
            <button onClick={() => show('timeline')}>Timeline</button>
          </>
        )}
        <button aria-pressed={view === 'sql'} onClick={() => show('sql')}>
          SQL preview
        </button>
      </div>
      {notice && (
        <p className="reviewNotice" role="status">
          {notice}
        </p>
      )}
      {view === 'sql' ? (
        <div className="code">
          <strong>Read-only SQL · {template}</strong>
          <pre tabIndex={0}>
            <code>{catalog.sql[template]}</code>
          </pre>
        </div>
      ) : (
        <div aria-live="polite" aria-busy={pending}>
          {pending ? (
            <p>Reading snapshot…</p>
          ) : error ? (
            <p role="alert">
              {error}{' '}
              <button className="link" onClick={() => void analyze()}>
                Retry
              </button>
            </p>
          ) : run && run.request.template === template ? (
            <Analysis imported={catalog.imported} run={run} key={run.id}>
              <Results run={run} />
            </Analysis>
          ) : (
            valid && supported && <p>Run the report to see results for these filters.</p>
          )}
        </div>
      )}
    </>
  )
}

const receipts = [
  { id: 'challenge', title: 'Challenge', icon: '◇' },
  { id: 'review', title: 'Review', icon: '✓' },
  { id: 'timeline', title: 'Timeline', icon: '↶' },
] as const
const experiments = [
  { id: 'lab', title: 'QueryMind', icon: '◫' },
  { id: 'research', title: 'Research', icon: '◎' },
] as const
const destinations = [...receipts, ...experiments]

function WorkspaceNavigation({
  template,
  view,
  select,
  show,
}: Pick<Props, 'template' | 'view' | 'select' | 'show'>) {
  const drawer = useRef<HTMLDialogElement>(null)
  const [narrow, setNarrow] = useState(() => matchMedia('(max-width: 740px)').matches)
  const [open, setOpen] = useState(false)
  const standard = view === 'results' || view === 'sql'
  const title = standard
    ? reports.find((r) => r.id === template)?.title
    : destinations.find((d) => d.id === view)?.title
  useEffect(() => {
    const mq = matchMedia('(max-width: 740px)')
    const resize = () => {
      drawer.current?.close()
      setOpen(false)
      setNarrow(mq.matches)
    }
    mq.addEventListener('change', resize)
    return () => mq.removeEventListener('change', resize)
  }, [])
  const rail = (title: string, items: typeof receipts | typeof experiments) => (
    <>
      <div className="micro reviewRail">{title}</div>
      {items.map((d) => (
        <button
          key={d.id}
          aria-pressed={view === d.id}
          onClick={() => {
            drawer.current?.close()
            if (d.id === 'challenge') select('Q1')
            show(d.id)
          }}
        >
          <small aria-hidden="true">{d.icon}</small> {d.title}
        </button>
      ))}
    </>
  )
  const links = (
    <>
      <div className="micro">Reports</div>
      {reports.map((r) => (
        <button
          key={r.id}
          aria-pressed={standard && template === r.id}
          onClick={() => {
            drawer.current?.close()
            select(r.id)
            show('results')
          }}
        >
          <small>{r.id}</small> {r.title}
        </button>
      ))}
      {rail('Receipts', receipts)}
      {rail('Experiments', experiments)}
    </>
  )
  if (!narrow) return links
  return (
    <div className="mobile">
      <button
        className="drawerTrigger"
        aria-haspopup="dialog"
        aria-controls="workspace-drawer"
        aria-expanded={open}
        onClick={() => {
          drawer.current?.showModal()
          setOpen(true)
        }}
      >
        <svg width="19" height="19" aria-hidden="true" viewBox="0 0 20 20">
          <path
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            d="M2 4h16M2 10h16M2 16h10"
          />
        </svg>
        Menu<span>{title}</span>
      </button>
      <dialog
        ref={drawer}
        id="workspace-drawer"
        className="workspaceDrawer glass"
        aria-label="Workspace navigation"
        onClose={() => setOpen(false)}
        onClick={(e) => {
          if (e.target !== e.currentTarget) return
          const bounds = e.currentTarget.getBoundingClientRect()
          if (
            e.clientX < bounds.left ||
            e.clientX > bounds.right ||
            e.clientY < bounds.top ||
            e.clientY > bounds.bottom
          )
            drawer.current?.close()
        }}
      >
        <div className="drawerHead">
          <strong>NeuroDB</strong>
          <button onClick={() => drawer.current?.close()} aria-label="Close menu">
            ×
          </button>
        </div>
        {links}
      </dialog>
    </div>
  )
}

export function Workspace({ template, select, view, show, active, activate }: Props) {
  const standard = view === 'results' || view === 'sql'
  const [datasets, list] = useState<Dataset[]>()
  const [id, choose] = useState(''),
    [error, fail] = useState('')
  const [attempt, retry] = useState(0)
  const section = useRef<HTMLElement>(null)
  const [tour, guide] = useState(false)
  const campus = datasets?.find((d) => d.name.startsWith('Campus Store •'))
  const [upload, desk] = useState(false)
  const next = useRef('')
  const dataset = datasets?.find((d) => d.id === id)
  useEffect(() => {
    if (!active) {
      const observer = new IntersectionObserver(
        (entries) => {
          if (entries[0].isIntersecting) activate(true)
        },
        { rootMargin: '0px 0px -10px' },
      )
      observer.observe(section.current!)
      return () => observer.disconnect()
    }
    const controller = new AbortController()
    fail('')
    async function load() {
      const data: Dataset[] = []
      while (true) {
        const page = await api<Dataset[]>('datasets?offset=' + data.length, controller.signal)
        data.push(...page)
        if (page.length < 100) break
      }
      if (!controller.signal.aborted) {
        list(data)
        choose(data.find((d) => d.id === next.current)?.id || data[0]?.id || '')
        next.current = ''
      }
    }
    load().catch((e) => {
      if (!controller.signal.aborted) fail(e.message)
    })
    return () => controller.abort()
  }, [active, attempt, activate])

  return (
    <section ref={section} id="reports" tabIndex={-1} aria-label="Report workspace">
      <div className="window glass">
        <aside>
          <div className="lights" aria-hidden="true">
            <i />
            <i />
            <i />
          </div>
          <WorkspaceNavigation
            template={template}
            view={view}
            select={select}
            show={(v) => {
              desk(false)
              guide(false)
              show(v)
            }}
          />
        </aside>
        <article>
          {standard && !tour && !upload && (
            <>
              <div className="micro">Reports / {template}</div>
              <h2>{reports.find((r) => r.id === template)!.title}</h2>
            </>
          )}
          {error ? (
            <p role="alert">
              {error}{' '}
              <button className="link" onClick={() => retry(attempt + 1)}>
                Retry
              </button>
            </p>
          ) : !datasets ? (
            <p role="status">Loading datasets…</p>
          ) : tour && standard && campus ? (
            <Tour id={campus.id} exit={() => guide(false)} />
          ) : upload && standard ? (
            <ImportDesk
              current={dataset}
              back={() => desk(false)}
              done={(key) => {
                desk(false)
                next.current = key
                list(undefined)
                select('Q1')
                show('results')
                retry(attempt + 1)
              }}
            />
          ) : !dataset ? (
            <p role="status">
              <button className="link" onClick={() => desk(true)}>
                Import CSV
              </button>{' '}
              No datasets yet. Run make seed, then{' '}
              <button className="link" onClick={() => retry(attempt + 1)}>
                reload
              </button>
              .
            </p>
          ) : (
            <>
              {standard && (
                <label className="fixture">
                  Dataset
                  <select value={id} onChange={(e) => choose(e.target.value)}>
                    {datasets.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name.split(' • ')[0]} · v{d.version_no} · {d.id.slice(0, 8)}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {standard && (
                <div className="reportActions">
                  <button className="link" onClick={() => desk(true)}>
                    Import CSV
                  </button>
                  {campus && (
                    <button className="link" onClick={() => guide(true)}>
                      90-second tour
                    </button>
                  )}
                </div>
              )}
              <Report
                key={dataset.id}
                {...{ dataset, template, view, show }}
                advance={(version) =>
                  list((ds) =>
                    ds?.map((d) => (d.id === dataset.id ? { ...d, version_no: version } : d)),
                  )
                }
              />
            </>
          )}
        </article>
      </div>
    </section>
  )
}
