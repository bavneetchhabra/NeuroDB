import { useEffect, useRef, useState } from 'react'
import { api, money } from './client'
import type { Run } from './Workspace'

type Round = {
  city: string
  observed_paise: number
  state: 'complete' | 'too_large' | 'unresolved'
  choices: { payment_id: string; amount_paise: number }[]
  reason: string | null
}
type Bounds = { min_paise: number; max_paise: number; scenario_count?: string }
type Check = Bounds & {
  payment_id: string
  order_id: string
  guaranteed_paise: number
  remaining_paise: number
  reduction_paise: number
}
type World = { total_paise: number; links: Record<string, string>; cities: Record<string, string> }
type Result = {
  state: 'complete'
  before: Bounds
  witnesses: [World, World]
  hypothetical: boolean
  visitor: Check
  suggested: Check | null
  basis?: 'one_check' | 'two_checks' | 'average' | null
  two_check_paise?: number | null
  options: Record<string, Record<string, string>>
  conditional: { assumptions: string[] }
}
type Outcome = Result | { state: 'unresolved' | 'too_large'; reason: string }
type Choice =
  | { payment_id: string; mode: 'demo' }
  | { payment_id: string; mode: 'hypothetical'; order_id: string }

function interval(b: Bounds) {
  return b.min_paise === b.max_paise
    ? money(b.min_paise)
    : money(b.min_paise) + ' – ' + money(b.max_paise)
}
function OutcomePanel({
  label,
  check,
  plan,
}: {
  label: string
  check: Check | null
  plan?: Pick<Result, 'basis' | 'two_check_paise'>
}) {
  return (
    <div className="outcome">
      <div className="micro">{label}</div>
      {check ? (
        <>
          <strong>
            {check.payment_id} → {check.order_id}
          </strong>
          <div className="afterRange">{interval(check)}</div>
          <div>
            <span title="Highest feasible total minus lowest feasible total">Uncertainty left</span>{' '}
            <b>{money(check.remaining_paise)}</b>
          </div>
          <div>
            Guaranteed reduction <b>{money(check.guaranteed_paise)}</b>
          </div>
          {plan?.basis === 'two_checks' && (
            <div>
              Guaranteed after two checks <b>{money(plan.two_check_paise!)}</b>
            </div>
          )}
        </>
      ) : (
        <p>The city total is already certain. No receipt can narrow it further.</p>
      )}
    </div>
  )
}

function Explanation({
  result,
  imported,
  city,
  choose,
}: {
  imported?: boolean
  result: Result
  city: string
  choose: (c: Choice) => void
}) {
  const { visitor, suggested, witnesses, options, before, hypothetical } = result
  const [low, high] = witnesses
  const changed = Object.keys(low.links).filter((p) => low.links[p] !== high.links[p])
  // A large report can have hundreds of links. Show the first few that differ.
  const brief = Object.keys(low.links).length > 20
  const shown = brief ? changed.slice(0, 8) : changed
  const rest = changed.length - shown.length
  const payment = visitor.payment_id
  const orders = Object.keys(options[payment])
  const cities = [...new Set(Object.values(options[payment]))]
  const sameCity = cities.length === 1 && orders.length === 2
  return (
    <>
      <p className="gameLead">
        {hypothetical ? 'Hypothetical receipt' : 'Demo receipt'} · Nothing approved
      </p>
      <p>
        Before checking, {city} could total <b>{interval(before)}</b>
        {before.scenario_count && ' across ' + before.scenario_count + ' possible mappings'}.
      </p>
      <div className="pair comparisons">
        <OutcomePanel label="Your choice" check={visitor} />
        <OutcomePanel label="Suggested check" check={suggested} plan={result} />
      </div>
      <p className="reason">
        {sameCity && (
          <>
            {orders[0]} and {orders[1]} are both in {cities[0]}, so {payment} goes to the same city
            either way.{' '}
          </>
        )}
        {visitor.reduction_paise === 0 ? (
          'Your check left the range unchanged. '
        ) : (
          <>
            Your check narrowed the range by <b>{money(visitor.reduction_paise)}</b>.{' '}
          </>
        )}
        {suggested && result.basis === 'two_checks' ? (
          <>
            No single receipt is certain to help here. Checking {suggested.payment_id} first, then
            the best follow-up, guarantees a reduction of at least{' '}
            <b>{money(result.two_check_paise!)}</b>.
          </>
        ) : suggested && result.basis === 'average' ? (
          <>
            No receipt is certain to help here. {suggested.payment_id} narrows the range most on
            average across its possible answers. This is not a guarantee.
          </>
        ) : (
          suggested && (
            <>
              Checking {suggested.payment_id} guarantees a reduction of at least{' '}
              <b>{money(suggested.guaranteed_paise)}</b>.
            </>
          )
        )}
      </p>
      <h3>{changed.length ? 'Two possible worlds' : 'One possible total'}</h3>
      <div className="pair witnesses">
        {(changed.length ? witnesses : [low]).map((world, i) => (
          <div className="witness" key={i}>
            <div className="micro">
              {changed.length ? (i ? 'High' : 'Low') : 'Example'} · {city}
            </div>
            <strong>{money(world.total_paise)}</strong>
            {Object.entries(world.links)
              .filter(([p]) => !brief || shown.includes(p))
              .map(([p, o]) => (
                <div key={p} className={changed.includes(p) ? 'changed' : ''}>
                  <span>
                    {p} → {o}
                  </span>
                  <span>{world.cities[p]}</span>
                </div>
              ))}
          </div>
        ))}
      </div>
      <p>
        {changed.length ? (
          <>
            {rest ? (
              <>
                {changed.length} payments change between these mappings. The first {shown.length}{' '}
                are shown.{' '}
              </>
            ) : (
              <>
                Only {changed.join(', ')} {changed.length === 1 ? 'changes' : 'change'} between
                these mappings.{' '}
              </>
            )}
            {shown.map((p) => (
              <span key={p}>
                {p} goes from {low.links[p]} in {low.cities[p]} to {high.links[p]} in{' '}
                {high.cities[p]}.{' '}
              </span>
            ))}
            That shifts {city}’s total by {money(high.total_paise - low.total_paise)}.
          </>
        ) : (
          'Every feasible mapping gives the same city total.'
        )}
      </p>
      <div className="alternates">
        <b>Try a different answer</b>
        {orders
          .filter((o) => o !== visitor.order_id)
          .map((o) => (
            <button
              className="pill"
              key={o}
              onClick={() => choose({ payment_id: payment, mode: 'hypothetical', order_id: o })}
            >
              What if {payment} → {o}?
            </button>
          ))}
        {hypothetical && !imported && (
          <button className="link" onClick={() => choose({ mode: 'demo', payment_id: payment })}>
            Restore demo answer
          </button>
        )}
      </div>
      <details>
        <summary>How the comparison works</summary>
        <p>
          Each side checks one receipt from the same starting case. For each receipt, take the
          widest range that could remain after any feasible answer. Subtract that width from the
          starting width. The largest positive reduction wins. If no single receipt guarantees
          progress, the suggestion looks two checks ahead, then at the average reduction across
          possible answers. Remaining ties go to the first payment ID in alphabetical order.
        </p>
        <ul>
          {result.conditional.assumptions.map((rule) => (
            <li key={rule}>{rule}</li>
          ))}
        </ul>
      </details>
    </>
  )
}

function obstacle(reason: string | null) {
  if (reason === 'contradictory_receipt') return 'This receipt conflicts with the possible orders.'
  if (reason === 'unreadable_receipt') return 'There is no readable receipt for this case.'
  if (reason === 'no_candidate') return 'A payment has no eligible order.'
  if (reason === 'deadline') return 'The comparison ran out of time.'
  return 'The search could not establish a complete set of mappings.'
}

export function Challenge({
  run,
  exit,
  imported,
}: {
  imported?: boolean
  run: Run
  exit: () => void
}) {
  const [seed, setSeed] = useState<number | null>(null)
  const [round, setRound] = useState<Round>()
  const [outcome, setOutcome] = useState<Outcome>()
  const [choice, setChoice] = useState<Choice>()
  const [error, setError] = useState('')
  const [attempt, retry] = useState(0)
  const [limit, extend] = useState(20)
  const heading = useRef<HTMLHeadingElement>(null)
  const path = 'runs/' + run.id + '/challenge' + (seed === null ? '' : '?seed=' + seed)
  useEffect(() => {
    const task = new AbortController()
    async function load() {
      try {
        if (choice) {
          const data = await api<Outcome>(path, task.signal, choice)
          if (!task.signal.aborted) setOutcome(data)
        } else {
          const data = await api<Round>(path, task.signal)
          if (!task.signal.aborted) setRound(data)
        }
      } catch (e) {
        if (!task.signal.aborted) setError((e as Error).message)
      }
    }
    void load()
    return () => task.abort()
  }, [path, attempt, choice])

  function reset(next: number | null) {
    setSeed(next)
    setRound(undefined)
    setOutcome(undefined)
    setChoice(undefined)
    setError('')
    extend(20)
    retry((n) => n + 1)
  }
  function choose(c: Choice) {
    setError('')
    setOutcome(undefined)
    setChoice(c)
  }
  useEffect(() => {
    heading.current?.focus({ preventScroll: true })
    document.getElementById('reports')?.scrollIntoView({ block: 'start' })
  }, [choice, attempt])
  const blind = seed !== null
  const pending = !round || (!!choice && !outcome)
  return (
    <div className="game">
      <div className="micro">
        {blind ? 'Blind practice · Seed ' + seed : 'City total · Version ' + run.request.version_no}
      </div>
      <h2 ref={heading} tabIndex={-1}>
        One Receipt Challenge
      </h2>
      {round && (
        <div className="observed">
          Observed in {round.city} <b>{money(round.observed_paise)}</b>
        </div>
      )}
      {error ? (
        <p role="alert">
          {error}{' '}
          <button
            className="link"
            onClick={() => {
              setError('')
              retry((n) => n + 1)
            }}
          >
            Retry
          </button>
        </p>
      ) : pending ? (
        <p role="status">{choice ? 'Checking ' + choice.payment_id + '…' : 'Loading receipts…'}</p>
      ) : (
        round && (
          <>
            {outcome ? (
              outcome.state === 'complete' ? (
                <>
                  <span className="srGame" role="status">
                    Your choice {outcome.visitor.payment_id} leaves{' '}
                    {money(outcome.visitor.remaining_paise)} of uncertainty.{' '}
                    {outcome.suggested && 'Suggested check ' + outcome.suggested.payment_id}
                  </span>
                  <Explanation
                    imported={!blind && imported}
                    city={round.city}
                    result={outcome}
                    choose={choose}
                  />
                </>
              ) : (
                <p role="status">
                  Unresolved. {obstacle(outcome.reason)} Review the evidence manually.
                </p>
              )
            ) : round.state !== 'complete' ? (
              <p role="status">Unresolved. {obstacle(round.reason)} Review the report evidence.</p>
            ) : !round.choices.length ? (
              <p role="status">
                No ambiguous payments to check. Try another report interval or a blind case.
              </p>
            ) : (
              <>
                <p className="gameLead">Which receipt tells you more about {round.city}’s total?</p>
                <p>
                  These payments have no order links. Pick one to narrow the range of possible
                  totals.
                </p>
                <div className="pair tickets">
                  {round.choices.slice(0, limit).map(({ payment_id, amount_paise }) => (
                    <button
                      key={payment_id}
                      className="ticket"
                      onClick={() => choose({ payment_id, mode: 'demo' })}
                    >
                      <span className="stub">
                        Payment {payment_id}
                        <i aria-hidden="true" />
                      </span>
                      <strong>{money(amount_paise)}</strong>
                      <span className="checkLine">
                        Check receipt <span aria-hidden="true">↗</span>
                      </span>
                    </button>
                  ))}
                </div>
                {round.choices.length > limit && (
                  <button className="link" onClick={() => extend(limit + 20)}>
                    Show more payments · {round.choices.length - limit} left
                  </button>
                )}
                <p className="gameNote">
                  {imported && !blind ? 'Hypothetical receipts' : 'Synthetic receipts'} · Your
                  choice won’t change the report.
                </p>
              </>
            )}
          </>
        )
      )}
      <div className="gameActions">
        {choice && (
          <button className="ink replay" onClick={() => reset(seed)}>
            Replay
          </button>
        )}
        <button
          className="pill blind"
          onClick={() => {
            const n = Math.floor(Math.random() * 2147483648)
            reset(n === seed ? (n + 1) % 2147483648 : n)
          }}
        >
          New blind case
        </button>
        {blind && (
          <button className="link" onClick={() => reset(null)}>
            Use report case
          </button>
        )}
        <button
          className="link exitGame"
          onClick={() => {
            exit()
            document.getElementById('reports')?.focus()
          }}
        >
          Back to report
        </button>
      </div>
    </div>
  )
}
