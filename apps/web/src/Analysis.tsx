import { Compatibility } from './Compatibility'
import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { api, mappings, money } from './client'
import type { Run } from './Workspace'

const Relationships = lazy(() => import('./Relationships'))
type Candidate = {
  order_id: string
  city: string
  feasible?: boolean
  rank_score?: number
  lag_seconds: number
  reasons: string[]
}
export type Finding = {
  id: string
  payment_id: string
  kind: string
  candidates: Candidate[]
  evidence: {
    merchant: string
    provider_ref: string
    amount_paise: number
    captured_at: string
    observed_order_id: string | null
    effective_order_id: string | null
    in_report: boolean
    source_city?: string
    retained_id?: string
    related?: string[]
    occupied?: string[]
    other_payment?: string
    alternative?: string
    affects_total?: boolean
    order_amount_paise?: number
    order_merchant?: string
    ordered_at?: string
  }
}
type Bounds = [number, number]
type Scenario = {
  links: Record<string, string>
  cities: Record<string, number>
  total_paise: number
}
export type Proof = {
  state: 'complete' | 'unresolved' | 'too_large'
  rules_version: string
  conflicts: string[]
  coverage?: { captures: number; joined: number; raw_paise: number; preview_paise: number }
  duplicate_preview: string[]
  components: { payments: string[]; combinations?: number; feasible?: number }[]
  conditional?: {
    scenario_count?: string
    assumptions: string[]
    ranges: Record<string, Bounds>
    withheld_cities?: string[]
    min_paise?: number
    max_paise?: number
    ledger?: { payment_id: string; cities: string[]; definite: boolean; amount_paise: number }[]
  }
  scenarios: Scenario[]
}
export const explanations: Record<string, string> = {
  missing_link: 'Missing order link',
  exact_retry: 'Exact retry',
  reference_conflict: 'Conflicting provider records',
  unknown_order: 'Order not found',
  duplicate_assignment: 'Order used more than once',
  amount_mismatch: 'Amount does not match the order',
  merchant_mismatch: 'Merchant does not match',
  outside_window: 'Outside the 30-minute window',
  possible_swap: 'Two linked payments could be swapped',
  no_candidate: 'No eligible order for a missing payment',
  no_matching: 'The payments compete for too few orders',
  payment_limit: 'More than 20 ambiguous payments',
  combination_limit: 'A connected group exceeds 256 combinations',
  deadline: 'Search time expired',
  contradictory_receipt: 'Receipt conflicts with every allowed mapping',
  truncated_input: 'Incomplete input',
  unsafe_amount: 'Amount exceeds the supported range',
}
const size = 20
function range([low, high]: Bounds) {
  return low === high ? money(low) : money(low) + ' – ' + money(high)
}
function FindingRow({ finding: f }: { finding: Finding }) {
  const e = f.evidence
  const viable = f.candidates.filter((c) => c.feasible === true)
  return (
    <div className="finding">
      <div className="issue">
        <strong>{f.payment_id}</strong>
        <span>
          {explanations[f.kind] || f.kind}
          {!e.in_report && ' · Outside report scope'}
        </span>
        <strong>{money(e.amount_paise)}</strong>
      </div>
      {f.candidates.length > 0 && (
        <ul className="branches" aria-label={'Eligible orders for ' + f.payment_id}>
          {f.candidates.map((c) => (
            <li key={c.order_id}>
              <b>{c.order_id}</b>
              <span>{c.city}</span>
              {c.rank_score != null && (
                <small>
                  Model rank{' '}
                  {1 +
                    f.candidates.filter((x) => x.rank_score != null && x.rank_score > c.rank_score!)
                      .length}
                  {f.candidates.filter((x) => x.rank_score === c.rank_score).length > 1
                    ? ' (tie)'
                    : ''}
                </small>
              )}
              {c.feasible === false && <span>Ruled out by other links</span>}
              <small>
                {c.lag_seconds % 60 === 0 ? c.lag_seconds / 60 + ' min' : c.lag_seconds + ' s'}{' '}
                before capture
              </small>
            </li>
          ))}
        </ul>
      )}
      {f.kind === 'missing_link' && (
        <p>
          {f.candidates.length === 0
            ? 'No free order meets all three rules.'
            : viable.length === 0
              ? 'Global feasibility is unresolved.'
              : new Set(viable.map((c) => c.city)).size > 1
                ? 'Feasible mappings place this payment in different cities.'
                : 'Every feasible mapping places this payment in ' + viable[0].city + '.'}
        </p>
      )}
      {e.retained_id && (
        <p>
          Same reference, time, amount and order as <b>{e.retained_id}</b>. The preview counts{' '}
          {e.retained_id} once.
        </p>
      )}
      {e.related && <p>Check the source records for {e.related.join(', ')} together.</p>}
      {e.other_payment && (
        <p>
          Also fits {e.alternative}, linked to {e.other_payment}.{' '}
          {e.affects_total === false
            ? 'City totals stay the same either way.'
            : 'Check the original receipts.'}
        </p>
      )}
      <details>
        <summary>Source evidence · {e.provider_ref}</summary>
        <p>
          {e.merchant} · {e.captured_at.replace('T', ' ').replace('+00:00', ' UTC')} · Observed
          order {e.observed_order_id ?? 'missing'}
        </p>
        {e.effective_order_id !== e.observed_order_id && (
          <p>Reviewed order {e.effective_order_id}</p>
        )}
        {e.order_amount_paise !== undefined && (
          <p>
            Order for {money(e.order_amount_paise)} · {e.order_merchant} · {e.ordered_at}
          </p>
        )}
        {f.kind === 'missing_link' && (
          <p>
            Only unassigned orders with the same merchant and amount, placed 0–30 minutes before
            capture, qualify. City is unrestricted.
          </p>
        )}
        {!!e.occupied?.length && <p>Already assigned · {e.occupied.join(', ')}</p>}
        <code>{f.kind}</code>
      </details>
    </div>
  )
}
function Worlds({ proof, offset }: { proof: Proof; offset: number }) {
  const summary = proof.conditional!
  const cities = Object.keys(summary.ranges)
  return (
    <>
      <p>
        Each row is one feasible mapping. Only the missing links vary. City endpoints may come from
        different rows.
      </p>
      <div className="tableBox" tabIndex={0} role="region" aria-label="Feasible mappings">
        <table className="worlds">
          <thead>
            <tr>
              <th>Case</th>
              <th>Links</th>
              {cities.map((c) => (
                <th key={c}>{c}</th>
              ))}
              <th>Combined</th>
            </tr>
          </thead>
          <tbody>
            {proof.scenarios.map((w, i) => (
              <tr key={offset + i}>
                <th scope="row">{offset + i + 1}</th>
                <td data-label="Links">
                  {Object.entries(w.links).map(([pid, oid]) => (
                    <span key={pid}>
                      {pid} → {oid}
                    </span>
                  ))}
                  {!Object.keys(w.links).length && 'Fixed'}
                </td>
                {cities.map((c) => (
                  <td key={c} data-label={c}>
                    {money(w.cities[c] ?? 0)}
                  </td>
                ))}
                <td data-label="Combined">{money(w.total_paise)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}
function Breakdown({
  run,
  proof,
  findings,
  offset,
  step,
}: {
  run: Run
  proof: Proof
  findings: Finding[]
  offset: number
  step: (n: number) => void
}) {
  const [first, jump] = useState(0)
  const [map, toggle] = useState(false)
  const [view, show] = useState('Evidence')
  const c = proof.coverage,
    summary = proof.conditional
  const city = run.request.city
  const tabs = ['Evidence', ...(summary?.scenario_count && c?.captures ? ['Scenarios'] : [])]
  return (
    <section className="proof results" aria-label="Report analysis">
      <div className="resultHead">
        <strong>Conditional preview · v{run.request.version_no}</strong>
        <span>{proof.rules_version} · Source unchanged</span>
      </div>
      <a className="evidenceLink" href={'/api/v1/runs/' + run.id + '/evidence'} download>
        Download run evidence · JSON
      </a>
      {!summary ? (
        <div role="status">
          <h3>{proof.state === 'too_large' ? 'Search limit reached' : 'Needs manual review'}</h3>
          {proof.conflicts.map((k) => (
            <p key={k}>{explanations[k] || k}.</p>
          ))}
          <p>No exact range is available for this case.</p>
        </div>
      ) : !c?.captures ? (
        <p>No captures in this interval. Try a different date.</p>
      ) : (
        <>
          {city && (
            <div className="estimate">
              <span>{city} · possible totals</span>
              <h3>{range([summary.min_paise!, summary.max_paise!])}</h3>
              <p>
                Observed {money((run.observed_rows[0] as { total_paise: number }).total_paise)} ·{' '}
                {mappings(summary.scenario_count)}
              </p>
            </div>
          )}
          {!city && (
            <>
              <h3>{mappings(summary.scenario_count)}</h3>
              {summary.ledger
                ? summary.ledger.map((row) => (
                    <div className="bound" key={row.payment_id}>
                      <b>{row.payment_id}</b>
                      <span>
                        {row.definite ? 'Definite' : 'Possible'} · {row.cities.join(' or ')}
                      </span>
                      <b>{money(row.amount_paise)}</b>
                    </div>
                  ))
                : Object.entries(summary.ranges).map(([name, values]) => (
                    <div className="bound" key={name}>
                      <span>{name}</span>
                      <strong>{range(values)}</strong>
                    </div>
                  ))}
            </>
          )}
          {!!summary.withheld_cities?.length && (
            <p>
              No range for {summary.withheld_cities.join(', ')}. A linked payment in this report
              could trade orders with one outside it.
            </p>
          )}
          <p>
            These bounds apply only under the matching rules. Values between the endpoints may be
            impossible.
          </p>
          <details>
            <summary>Matching rules and search</summary>
            <ul>
              {summary.assumptions.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
            {summary.scenario_count ? (
              proof.components.map((g) => (
                <p key={g.payments[0]}>
                  {g.payments.join(', ')} · {g.feasible} of {g.combinations} combinations feasible
                </p>
              ))
            ) : (
              <p>
                {proof.components.length}{' '}
                {proof.components.length === 1 ? 'group' : 'separate groups'} of competing payments.
                The range is exact, but the individual mappings are not listed.
              </p>
            )}
          </details>
        </>
      )}
      {!!c?.captures && (
        <div className="coverage">
          <span>
            Joined before city filter{' '}
            <b>
              {c.joined} of {c.captures}
            </b>
          </span>
          <span>
            Captured <b>{money(c.raw_paise)}</b>
          </span>
          {summary && (
            <span>
              After removing retries <b>{money(c.preview_paise)}</b>
            </span>
          )}
        </div>
      )}
      <div className="tools">
        <button aria-expanded={map} onClick={() => toggle(!map)}>
          {map ? 'Hide relationships' : 'Explore relationships'}
        </button>
      </div>
      {map && (
        <Suspense fallback={<p role="status">Loading graph…</p>}>
          <Relationships key={offset} {...{ run, proof, findings, offset }} />
        </Suspense>
      )}
      <div className="switcher">
        {tabs.map((t) => (
          <button type="button" key={t} aria-pressed={t === view} onClick={() => show(t)}>
            {t === 'Evidence' ? 'DataDNA · ' + findings.length : 'ProofDB · Scenarios'}
          </button>
        ))}
      </div>
      {view === 'Evidence' ? (
        <>
          <h4>Payment evidence</h4>
          {findings.length > 20 && (
            <div className="tools">
              <button disabled={!first} onClick={() => jump(first - 20)}>
                Earlier issues
              </button>
              {first + 1}–{Math.min(first + 20, findings.length)} of {findings.length}
              <button disabled={first + 20 >= findings.length} onClick={() => jump(first + 20)}>
                Later issues
              </button>
            </div>
          )}
          {findings.slice(first, first + 20).map((f) => (
            <FindingRow key={f.id} finding={f} />
          ))}
          {!findings.length && (
            <p>
              {summary ? 'No issues detected by these rules.' : 'No individual findings available.'}
            </p>
          )}
        </>
      ) : (
        <>
          <h4>Possible mappings</h4>
          <Worlds proof={proof} offset={offset} />
          {BigInt(summary!.scenario_count!) > size && (
            <div className="switcher">
              <button disabled={!offset} onClick={() => step(offset - size)}>
                Previous
              </button>
              <button
                disabled={BigInt(offset + size) >= BigInt(summary!.scenario_count!)}
                onClick={() => step(offset + size)}
              >
                Next
              </button>
            </div>
          )}
        </>
      )}
    </section>
  )
}

export function Analysis({
  run,
  children,
  imported,
}: {
  imported?: boolean
  run: Run
  children: ReactNode
}) {
  const [result, set] = useState<{ proof: Proof; findings: Finding[]; offset: number }>()
  const [pending, wait] = useState(false),
    [error, fail] = useState(''),
    [opened, open] = useState(false)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])
  async function load(offset = 0) {
    wait(true)
    fail('')
    open(true)
    const controller = new AbortController()
    request.current?.abort()
    request.current = controller
    const path = 'runs/' + run.id + '/'
    try {
      const proof = await api<Proof>(
        path + 'scenarios?limit=' + size + '&offset=' + offset,
        controller.signal,
        result ? undefined : {},
      )
      const findings = result?.findings ?? []
      if (!result)
        while (true) {
          const list = await api<Finding[]>(
            path + 'findings?limit=100&offset=' + findings.length,
            controller.signal,
          )
          findings.push(...list)
          if (list.length < 100) break
        }
      if (!controller.signal.aborted) set({ proof, findings, offset })
    } catch (e) {
      if (!controller.signal.aborted) fail((e as Error).message)
    } finally {
      if (!controller.signal.aborted) wait(false)
    }
  }
  const missingScores = result?.findings.some((f) => f.candidates.some((c) => c.rank_score == null))
  return (
    <>
      {run.compatibility ? (
        <Compatibility data={run.compatibility} run={run.id} />
      ) : (
        <div className="modelFlag">
          {run.model_versions?.pair_ranker && !missingScores ? (
            <>
              <b>Rules + XGBoost</b>Advisory ranking · {run.model_versions.pair_ranker.slice(0, 8)}
            </>
          ) : (
            <>
              <b>Rules only</b>
              {imported
                ? 'CSV imports use deterministic matching.'
                : 'Ranking model unavailable.'}{' '}
              All eligible orders remain visible.
            </>
          )}
        </div>
      )}
      <div className="analysisToggle">
        <button
          className="glass"
          disabled={pending}
          aria-expanded={opened}
          onClick={() => (opened ? open(false) : result ? open(true) : void load())}
        >
          {pending
            ? 'Analyzing…'
            : opened
              ? run.request.version_no
                ? 'Back to approved report'
                : 'Back to observed'
              : result
                ? 'Show analysis'
                : 'Analyze payments'}
        </button>
        <small>{opened ? 'Preview only' : 'Check links and retries'}</small>
      </div>
      {!opened ? (
        children
      ) : (
        <>
          {pending && <p role="status">Checking every eligible order…</p>}
          {error && (
            <p role="alert">
              {error}{' '}
              <button className="link" onClick={() => void load()}>
                Retry
              </button>
            </p>
          )}
          {result && <Breakdown run={run} {...result} step={load} />}
        </>
      )}
    </>
  )
}
