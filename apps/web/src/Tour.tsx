import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { api, money } from './client'
import { Challenge } from './Challenge'
import type { Run } from './Workspace'
import type { Proof, Finding } from './Analysis'
import { History } from './QueryLab'
const Relationships = lazy(() => import('./Relationships'))
const steps = [
  [
    '15 s · Observe',
    'What did the join leave out?',
    'Start with the original Campus Store rows. A missing order has no verified city. A retry can also inflate the joined sum.',
  ],
  [
    '25 s · Investigate',
    'Which links could be true?',
    'Select a flagged payment in the table. Preview a link or explain a model ranking. Only the rules and feasible mappings determine the bounds.',
  ],
  [
    '30 s · Decide',
    'Which receipt would you check?',
    'Choose a payment. Compare the remaining uncertainty with the suggested check. A narrow interval still depends on a truthful receipt.',
  ],
  [
    '20 s · Measure',
    'Would you keep the index?',
    'Compare a saved PostgreSQL run with its baseline. Check the tail latency and write overhead before looking at the plan.',
  ],
]
export function Tour({ id, exit }: { id: string; exit: () => void }) {
  const [step, move] = useState(0),
    [error, fail] = useState(''),
    [data, set] = useState<{ run: Run; proof: Proof; findings: Finding[] }>()
  const top = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    const a = new AbortController()
    async function load() {
      const run = await api<Run>('runs', a.signal, {
        dataset_id: id,
        version_no: 0,
        template: 'Q1',
        city: 'Pune',
        start_utc: '2026-11-12T00:00:00Z',
        end_utc: '2026-11-13T00:00:00Z',
      })
      const base = 'runs/' + run.id + '/'
      const proof = await api<Proof>(base + 'scenarios', a.signal, {})
      const findings = await api<Finding[]>(base + 'findings', a.signal)
      if (!a.signal.aborted) set({ run, proof, findings })
    }
    load().catch((e) => {
      if (!a.signal.aborted) fail(e.message)
    })
    return () => a.abort()
  }, [id])
  useEffect(() => {
    top.current?.focus({ preventScroll: true })
    document.getElementById('reports')?.scrollIntoView()
  }, [step])
  const [time, question, hint] = steps[step]
  return (
    <div className="tour">
      <div className="micro">
        90-second tour · {step + 1} / {steps.length} · {time}
      </div>
      <h2 tabIndex={-1} ref={top}>
        {question}
      </h2>
      <p>{hint}</p>
      <div className="tools">
        {step > 0 && <button onClick={() => move(step - 1)}>Previous step</button>}
        {step + 1 < steps.length && <button onClick={() => move(step + 1)}>Next step</button>}
        <button onClick={exit}>End tour</button>
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : !data ? (
        <p role="status">Opening original snapshot…</p>
      ) : step === 0 ? (
        <div className="results">
          <div className="amount">
            <span>Observed · {data.run.request.city}</span>
            <strong>
              {money((data.run.observed_rows[0] as { total_paise: number }).total_paise)}
            </strong>
          </div>
          <p>
            {data.run.omitted_count} unlinked captures · {money(data.run.omitted_paise)} across
            cities
          </p>
          <p>
            {data.findings.length} findings · {data.proof.duplicate_preview.length} exact retries
          </p>
          {data.proof.conditional && (
            <p>
              Conditional range · {money(data.proof.conditional.min_paise!)} –{' '}
              {money(data.proof.conditional.max_paise!)} over{' '}
              {data.proof.conditional.scenario_count} mappings.
            </p>
          )}
        </div>
      ) : step === 1 ? (
        <Suspense fallback={<p>Opening graph…</p>}>
          <Relationships {...data} offset={0} />
        </Suspense>
      ) : step === 2 ? (
        <Challenge run={data.run} exit={exit} />
      ) : (
        <History />
      )}
    </div>
  )
}
