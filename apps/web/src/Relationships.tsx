import { ExplainLinks } from './Explanations'
import cytoscape, { type Core, type ElementDefinition } from 'cytoscape'
import { useState, useEffect, useRef, useMemo } from 'react'
import { api, money } from './client'
import { explanations, type Finding, type Proof } from './Analysis'
import type { Run } from './Workspace'
import './studio.css'

type Row = {
  payment_id: string
  merchant: string
  provider_ref: string
  amount_paise: number
  captured_at: string
  target?: string
  city?: string
  assigned_order_id?: string
}
type Page = {
  rows: Row[]
  more: boolean
  preview?: { min_paise: number; max_paise: number; scenario_count?: string }
}
const palette = {
  Confirmed: '#187269',
  Missing: '#ae4607',
  Candidate: '#4a59b6',
  Ranked: '#63358b',
  Retry: '#a33550',
  Approved: '#125585',
}
type Kind = keyof typeof palette
const kinds = Object.keys(palette) as Kind[]
const layout = {
  name: 'breadthfirst',
  directed: true,
  spacingFactor: 1.22,
  padding: 16,
  avoidOverlap: true,
}
function MapView({ items, select }: { items: ElementDefinition[]; select: (id: string) => void }) {
  const container = useRef<HTMLDivElement>(null),
    core = useRef<Core | null>(null)
  const [tip, set] = useState('')
  const [hover, point] = useState<{ x: number; y: number; content: string }>()
  useEffect(() => {
    const cy = cytoscape({
      container: container.current!,
      elements: items,
      layout,
      minZoom: 0.08,
      maxZoom: 3,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            width: 105,
            height: 49,
            shape: 'round-rectangle',
            'background-color': 'data(fill)',
            color: '#121830',
            'font-size': 13,
            'font-weight': 600,
            'text-valign': 'center',
            'text-wrap': 'wrap',
            'border-color': '#758199',
            'border-width': 1,
          },
        },
        {
          selector: 'edge',
          style: {
            width: 2,
            'curve-style': 'bezier',
            'target-arrow-shape': 'triangle',
            'line-color': 'data(color)',
            'target-arrow-color': 'data(color)',
            label: 'data(label)',
            'font-size': 11,
            'text-background-color': '#f3f6ff',
            'text-background-opacity': 1,
            'text-background-padding': '2px',
          },
        },
        { selector: '.dashed', style: { 'line-style': 'dashed' } },
        {
          selector: '.lit',
          style: { width: 5, 'line-color': '#006356', 'target-arrow-color': '#006356' },
        },
        { selector: 'node:selected', style: { 'border-width': 4, 'border-color': '#19448c' } },
      ],
    })
    core.current = cy
    cy.on('tap', 'node', (e) => {
      set(e.target.data('tip'))
      if (e.target.data('payment')) select(e.target.data('payment'))
    })
    cy.on('mouseover', 'node,edge', (e) =>
      point({
        x: Math.max(0, Math.min(cy.width() - 210, e.renderedPosition.x + 8)),
        y: Math.min(cy.height() - 80, e.renderedPosition.y + 12),
        content: e.target.data('tip'),
      }),
    )
    cy.on('mouseout drag pan zoom', () => point(undefined))
    const observer = new ResizeObserver(() => {
      cy.resize()
      cy.fit(undefined, 18)
    })
    observer.observe(container.current!)
    return () => {
      observer.disconnect()
      cy.destroy()
    }
  }, [items, select])
  return (
    <>
      <div style={{ position: 'relative' }}>
        <div className="map" aria-hidden="true" ref={container} />
        {hover && (
          <div className="mapTip" style={{ left: hover.x, top: hover.y }}>
            {hover.content}
          </div>
        )}
      </div>
      <p>{tip || 'Drag nodes to rearrange. Scroll or pinch to zoom. Select a node for details.'}</p>
      <div className="tools">
        <button onClick={() => core.current?.fit(undefined, 16)}>Fit to screen</button>
        <button onClick={() => core.current?.layout(layout).run()}>Reset layout</button>
        {[0.8, 1.25].map((n) => (
          <button
            key={n}
            onClick={() => {
              const c = core.current!
              c.zoom({
                level: c.zoom() * n,
                renderedPosition: { x: c.width() / 2, y: c.height() / 2 },
              })
            }}
          >
            {n > 1 ? 'Zoom in' : 'Zoom out'}
          </button>
        ))}
      </div>
    </>
  )
}

export default function Relationships({
  run,
  proof,
  findings,
  offset,
}: {
  run: Run
  proof: Proof
  findings: Finding[]
  offset: number
}) {
  const [compact, focusOne] = useState(() => matchMedia('(max-width:740px)').matches)
  const [query, edit] = useState(''),
    [search, find] = useState(''),
    [skip, page] = useState(0),
    [pid, select] = useState('')
  const [result, set] = useState<Page>(),
    [error, fail] = useState(''),
    [link, preview] = useState(''),
    [world, choose] = useState(-1)
  const [hide, filter] = useState<Kind[]>([]),
    [part, more] = useState(0)
  const root = useRef<HTMLDivElement>(null)
  const [full, toggle] = useState(false)
  useEffect(() => {
    const mq = matchMedia('(max-width:740px)')
    const resize = () => focusOne(mq.matches)
    mq.addEventListener('change', resize)
    return () => mq.removeEventListener('change', resize)
  }, [])
  useEffect(() => {
    const exit = () => toggle(document.fullscreenElement === root.current)
    document.addEventListener('fullscreenchange', exit)
    return () => document.removeEventListener('fullscreenchange', exit)
  }, [])
  function load(s: string) {
    find(s)
    edit(s)
    page(0)
    select('')
    preview('')
    choose(-1)
    more(0)
  }
  useEffect(() => {
    const a = new AbortController()
    set(undefined)
    fail('')
    api<Page>(
      'runs/' +
        run.id +
        '/relationships?' +
        new URLSearchParams({ search, offset: String(skip), ...(link ? { order: link } : {}) }),
      a.signal,
    )
      .then((data) => {
        if (!a.signal.aborted) set(data)
      })
      .catch((e) => {
        if (!a.signal.aborted) fail(e.message)
      })
    return () => a.abort()
  }, [run.id, search, skip, link])
  useEffect(() => more(0), [pid, skip])
  const rows = result?.rows
  const selected = rows?.find((r) => r.payment_id === pid) ?? rows?.[0]
  const highlight = proof.scenarios[world]?.links
  const pickNode = useMemo(
    () => (id: string) => {
      if (rows?.some((r) => r.payment_id === id)) select(id)
      else load(id)
    },
    [rows],
  )
  const items = useMemo(() => {
    const nodes = new Map<string, ElementDefinition>(),
      edges: ElementDefinition[] = []
    function node(kind: string, id: string, tip: string, fill: string, payment?: string) {
      const key = kind + ':' + id
      if (!nodes.has(key))
        nodes.set(key, {
          data: {
            id: key,
            label: kind + '\n' + (id.length > 12 ? id.slice(0, 10) + '…' : id),
            tip,
            fill,
            payment,
          },
        })
      return key
    }
    for (const r of compact && selected ? [selected] : (rows ?? [])) {
      const p = r.payment_id,
        issues = findings.filter((f) => f.payment_id === p),
        retry = issues.find((f) => f.evidence.retained_id)?.evidence.retained_id
      const payment = (id: string) =>
        node(
          'Payment',
          id,
          id === p ? p + ' · ' + money(r.amount_paise) + ' · ' + r.captured_at : id,
          '#fff1c7',
          id,
        )
      const source = payment(p)
      const edge = (from: string, to: string, label: string, color: string, classes = '') =>
        edges.push({
          data: { source: from, target: to, label, color, tip: label + ' · ' + from + ' → ' + to },
          classes,
        })
      const m = node('Merchant', r.merchant, r.merchant, '#e8e6ff')
      edge(m, source, '', '#929ab4')
      const order = (id: string, city?: string) =>
        node('Order', id, id + ' · ' + (city || 'Order unavailable'), '#d1f5ed')
      if (retry && !hide.includes('Retry')) edge(source, payment(retry), 'Retry', palette.Retry)
      if (r.target) {
        const kind = r.assigned_order_id ? 'Approved' : r.city ? 'Confirmed' : 'Missing'
        if (!hide.includes(kind))
          edge(
            source,
            order(r.target, r.city),
            issues.length && !retry ? 'Check link' : kind,
            palette[kind],
          )
      } else {
        if (!hide.includes('Missing'))
          edge(
            source,
            node('Missing', p, 'No stored link for ' + p, '#ffdcca'),
            'Missing',
            palette.Missing,
            'dashed',
          )
        const candidates = issues.find((f) => f.kind === 'missing_link')?.candidates ?? []
        const start = selected?.payment_id === p ? part : 0
        for (const c of candidates.slice(start, start + 6)) {
          const ranked = c.rank_score != null,
            lit = (highlight?.[p] ?? (search === p ? link : '')) === c.order_id
          if (hide.includes('Candidate') || (ranked && hide.includes('Ranked'))) continue
          const rank = ranked
            ? 'Rank ' + (1 + candidates.filter((x) => x.rank_score! > c.rank_score!).length)
            : 'Candidate'
          edge(
            source,
            order(c.order_id, c.city),
            lit ? 'Selected' : rank,
            ranked ? palette.Ranked : palette.Candidate,
            'dashed' + (lit ? ' lit' : ''),
          )
        }
      }
    }
    return [...nodes.values(), ...edges]
  }, [compact, rows, findings, part, selected, hide, highlight, search, link])
  const issues = findings.filter((f) => f.payment_id === selected?.payment_id)
  const cs = issues.find((f) => f.kind === 'missing_link')?.candidates ?? []
  const city = run.request.city,
    summary = proof.conditional
  const example = findings.find((f) => f.candidates.length > 1) ?? findings[0]
  return (
    <div className="studio" ref={root}>
      <div className="micro">DataDNA / ProofDB · v{run.request.version_no}</div>
      <h3>Relationship explorer</h3>
      <p>Report links and eligible orders. GraphSAGE uses a separate training graph.</p>
      <div className="tools">
        <label>
          Payment or order ID
          <input
            value={query}
            onChange={(e) => edit(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') load(query.trim())
            }}
          />
        </label>
        <button onClick={() => load(query.trim())}>Search</button>
        <button onClick={() => load('')}>Clear</button>
        {example && <button onClick={() => load(example.payment_id)}>Focus a finding</button>}
        {document.fullscreenEnabled && (
          <button
            onClick={() =>
              void (full ? document.exitFullscreen() : root.current!.requestFullscreen()).catch(
                () => fail('Fullscreen unavailable.'),
              )
            }
          >
            {full ? 'Exit fullscreen' : 'Fullscreen'}
          </button>
        )}
      </div>
      <div className="tools">
        {kinds.map((k) => (
          <button
            key={k}
            aria-pressed={!hide.includes(k)}
            onClick={() => filter(hide.includes(k) ? hide.filter((x) => x !== k) : [...hide, k])}
          >
            <i
              style={{
                borderTop:
                  '3px ' +
                  (['Missing', 'Ranked', 'Candidate'].includes(k) ? 'dashed' : 'solid') +
                  ' ' +
                  palette[k],
              }}
            />
            {k}
          </button>
        ))}
      </div>
      {proof.scenarios.length > 0 && (
        <label>
          Highlight a possible world
          <select
            value={world}
            onChange={(e) => {
              preview('')
              choose(+e.target.value)
            }}
          >
            <option value={-1}>All links</option>
            {proof.scenarios.map((w, i) => (
              <option key={i} value={i}>
                World {offset + i + 1} · {money(city ? (w.cities[city] ?? 0) : w.total_paise)}
              </option>
            ))}
          </select>
        </label>
      )}
      {error ? (
        <p role="alert">
          {error}{' '}
          <button className="link" onClick={() => load('')}>
            Clear search
          </button>
        </p>
      ) : !rows ? (
        <p role="status">Loading neighborhood…</p>
      ) : !selected ? (
        <p>No matching captures. Clear the search to browse.</p>
      ) : (
        <>
          {rows.length > 1 && (
            <div className="tools">
              <button aria-pressed={compact} onClick={() => focusOne(!compact)}>
                {compact ? 'Show neighborhood' : 'Focus one payment'}
              </button>
              {compact && (
                <label>
                  Focus payment
                  <select value={selected.payment_id} onChange={(e) => select(e.target.value)}>
                    {rows.map((r) => (
                      <option key={r.payment_id}>{r.payment_id}</option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          )}
          <MapView items={items} select={pickNode} />
          <div className="tools">
            {skip > 0 && <button onClick={() => page(skip - 6)}>Previous payments</button>}
            {result?.more && <button onClick={() => page(skip + 6)}>Next payments</button>}
          </div>
          <h4>
            {selected.payment_id} · {money(selected.amount_paise)}
          </h4>
          <p>
            {selected.merchant} · {selected.captured_at} · {selected.provider_ref}
          </p>
          <strong>
            {issues.map((f) => explanations[f.kind]).join(' · ') || 'No issue detected'}
          </strong>
          {city && summary && (
            <p role="status">
              {city} · {money(summary.min_paise!)} – {money(summary.max_paise!)}
              {result?.preview && (
                <>
                  {' '}
                  →{' '}
                  <b>
                    {money(result.preview.min_paise)} – {money(result.preview.max_paise)}
                  </b>{' '}
                  {result.preview.scenario_count &&
                    ' · ' + result.preview.scenario_count + ' remaining mappings'}{' '}
                  · preview only
                </>
              )}
            </p>
          )}
          {cs.length > 0 && (
            <>
              <p>
                Matching merchant and amount, free order within 30 minutes. A higher raw score ranks
                first. Ties share a rank.
              </p>
              {cs.slice(part, part + 6).map((c) => (
                <div key={c.order_id} className="tools">
                  <b>
                    {c.order_id} · {c.city}
                  </b>{' '}
                  {c.lag_seconds}s before{' '}
                  {c.rank_score != null
                    ? ' · Rank ' +
                      (1 + cs.filter((x) => x.rank_score! > c.rank_score!).length) +
                      ' · ' +
                      c.rank_score.toFixed(4)
                    : ' · Rules only'}
                  {c.feasible === false
                    ? 'Infeasible'
                    : city &&
                      c.feasible && (
                        <button
                          onClick={() => {
                            load(selected.payment_id)
                            preview(c.order_id)
                          }}
                        >
                          Preview {c.order_id}
                        </button>
                      )}
                </div>
              ))}
              {part > 0 && <button onClick={() => more(part - 6)}>Earlier candidates</button>}
              {part + 6 < cs.length && (
                <button onClick={() => more(part + 6)}>More candidates</button>
              )}
            </>
          )}
          {issues
            .filter((f) => f.kind === 'missing_link')
            .map((f) => (
              <ExplainLinks key={f.id} run={run} finding={f} />
            ))}
          <h4>Relationship table</h4>
          <div className="tableBox" tabIndex={0} role="region" aria-label="All links on this page">
            <table>
              <thead>
                <tr>
                  <th>Payment</th>
                  <th>Merchant</th>
                  <th>Stored link</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.payment_id}>
                    <td>
                      <button
                        className="link"
                        onClick={() => {
                          select(r.payment_id)
                          more(0)
                        }}
                      >
                        {r.payment_id}
                      </button>
                    </td>
                    <td>{r.merchant}</td>
                    <td>
                      {r.target ?? 'Missing'} {r.assigned_order_id && ' · Approved'}
                    </td>
                    <td>
                      {findings
                        .filter((f) => f.payment_id === r.payment_id)
                        .map((f) =>
                          [
                            explanations[f.kind],
                            f.evidence.retained_id,
                            ...f.candidates.map(
                              (c) =>
                                c.order_id + (highlight?.[r.payment_id] === c.order_id ? ' ✓' : ''),
                            ),
                          ]
                            .filter(Boolean)
                            .join(' · '),
                        )
                        .join(', ') || 'No flags'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
