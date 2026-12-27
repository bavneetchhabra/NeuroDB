import { useEffect, useRef, useState } from 'react'
import { Compatibility, type CompatibilityReport, type Mode } from './Compatibility'
import { api } from './client'
import './studio.css'
const names = ['orders', 'payments'] as const
type Name = (typeof names)[number]
type Mapping = Record<string, Record<string, string>>
type Report = {
  compatibility: CompatibilityReport
  files: Record<
    Name,
    {
      columns: string[]
      fields: string[]
      sample: string[][]
      mapping: Record<string, string>
      types: string[]
      count: number
      bad: [number, string][]
    }
  >
  invalid: number
  errors: string[]
  warnings: string[]
}
const samples: Record<Name, string> = {
  orders: `order_id,merchant_id,amount,currency,city,ordered_at
O1,M1,500.50,INR,Pune,2026-02-01T08:00:00Z
O2,M1,700,INR,Pune,2026-02-01T08:01:00Z
O3,M1,700,INR,Delhi,2026-02-01T08:02:00Z
`,
  payments: `payment_id,merchant_id,amount,currency,transaction_reference,captured_at,order_id
P1,M1,500.50,INR,R1,2026-02-01T08:05:00Z,O1
P2,M1,700,INR,R2,2026-02-01T08:06:00Z,
`,
}
type Dataset = { id: string; name: string; version_no: number }
export function ImportDesk({
  done,
  current,
  back,
}: {
  done: (id: string) => void
  current?: Dataset
  back: () => void
}) {
  const [domain, declare] = useState('unknown'),
    [mode, choose] = useState<Mode>('auto'),
    [unit, units] = useState('rupees')
  const [example, pick] = useState('compatible')
  async function trySample() {
    update(0)
    fail('')
    try {
      const data = await api<Record<Name, string>>(
        'samples/' + example,
        new AbortController().signal,
      )
      put(
        Object.fromEntries(
          names.map((k) => [
            k,
            new File([data[k]], example + '-' + k + '.csv', { type: 'text/csv' }),
          ]),
        ),
      )
      declare('receipts')
      units('rupees')
      choose('auto')
      title('Synthetic ' + example)
      show(undefined)
      map({})
    } catch (e) {
      fail((e as Error).message)
    } finally {
      update(undefined)
    }
  }
  function download(k: Name) {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(files[k]!)
    a.download = files[k]!.name
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  }
  const [token, auth] = useState(''),
    [name, title] = useState(''),
    [files, put] = useState<Partial<Record<Name, File>>>({})
  const [error, fail] = useState(''),
    [progress, update] = useState<number>(),
    [report, show] = useState<Report>(),
    [mapping, map] = useState<Mapping>({}),
    [dirty, change] = useState(false),
    [confirm, verify] = useState('')
  const request = useRef<XMLHttpRequest | null>(null)
  useEffect(() => () => request.current?.abort(), [])
  const busy = progress !== undefined
  function file(k: Name, f?: File) {
    if (busy) return
    show(undefined)
    choose('auto')
    declare('unknown')
    map({})
    fail('')
    if (f && (!/\.csv$/i.test(f.name) || f.size > 1048576 || !f.size)) {
      fail('Select a nonempty .csv file no larger than 1 MiB.')
      f = undefined
    }
    put((prev) => ({ ...prev, [k]: f }))
  }
  async function send(commit = false) {
    fail('')
    update(0)
    try {
      const payload: Record<string, string> = {}
      for (const k of names)
        payload[k] = new TextDecoder('utf-8', { fatal: true }).decode(await files[k]!.arrayBuffer())
      const xhr = (request.current = new XMLHttpRequest())
      xhr.open('POST', '/api/v1/imports?commit=' + commit)
      xhr.setRequestHeader('Authorization', 'Bearer ' + token.trim())
      xhr.setRequestHeader('Content-Type', 'application/json')
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) update(Math.round((e.loaded / e.total) * 100))
      }
      xhr.onload = () => {
        update(undefined)
        try {
          const data = JSON.parse(xhr.responseText)
          if (xhr.status !== 200) {
            fail(data.message || 'Import failed.')
            return
          }
          if (commit) {
            done(data.id)
            return
          }
          if (!data.compatibility.eligible.length && mode === 'hybrid') choose('auto')
          show(data)
          change(false)
          map(Object.fromEntries(names.map((k) => [k, data.files[k].mapping])))
        } catch {
          fail('Unexpected server response. Check the local API.')
        }
      }
      xhr.onerror = () => {
        fail('Could not reach the local API.')
        update(undefined)
      }
      xhr.send(JSON.stringify({ ...payload, mapping, name: name.trim(), domain, unit, mode }))
    } catch {
      fail('Use UTF-8 CSV with the local operator credential.')
      update(undefined)
    }
  }
  async function archive() {
    if (!current || confirm !== current.name) return
    update(0)
    fail('')
    try {
      await api(
        'datasets/' + current.id + '/archive',
        new AbortController().signal,
        { confirm: current.id, version_no: current.version_no },
        { token: token.trim() },
      )
      done('')
    } catch (e) {
      fail((e as Error).message)
    } finally {
      update(undefined)
    }
  }
  return (
    <div className="studio importDesk">
      <div className="micro">Local workspace / CSV</div>
      <h2>Import a dataset</h2>
      <button className="link" onClick={back} disabled={busy}>
        Back to report
      </button>
      <p>
        Use de-identified records. Anyone with local access can read reports. Files stay on this
        machine and are excluded from training. Each import creates a separate dataset.
      </p>
      <h3>1 · Choose files</h3>
      <p>
        UTF-8, comma separated, up to 1 MiB and 5,000 records each. INR in rupees. Include seconds
        and a timezone on every timestamp.
      </p>
      <div className="tools">
        <label>
          Synthetic example
          <select disabled={busy} value={example} onChange={(e) => pick(e.target.value)}>
            <option value="compatible">Compatible receipts</option>
            <option value="partial">Partial · linked captures</option>
            <option value="incompatible">Incompatible · precise timestamps</option>
            <option value="missing">Missing relationship</option>
            <option value="retries">Exact duplicate retry</option>
            <option value="unusual">Unusual payment amount</option>
          </select>
        </label>
        <button disabled={busy} onClick={trySample}>
          Try Sample Dataset
        </button>
      </div>
      <div className="duo">
        {names.map((k) => (
          <div
            key={k}
            className="drop"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              file(k, e.dataTransfer.files[0])
            }}
          >
            <label>
              Drop {k} CSV or browse
              <input
                type="file"
                accept=".csv"
                disabled={busy}
                aria-label={k + ' CSV'}
                onChange={(e) => {
                  file(k, e.target.files?.[0])
                  e.target.value = ''
                }}
              />
            </label>
            <p>{files[k]?.name || 'No file selected'}</p>
            {files[k] && (
              <div className="tools">
                <button onClick={() => download(k)}>Download selected {k}</button>
              </div>
            )}
            <a
              href={'data:text/csv;charset=utf-8,' + encodeURIComponent(samples[k])}
              download={k + '.csv'}
            >
              Download {k} template
            </a>
          </div>
        ))}
      </div>
      <div className="tools">
        <label>
          Payment domain
          <select
            disabled={busy}
            value={domain}
            onChange={(e) => {
              declare(e.target.value)
              change(true)
            }}
          >
            <option value="unknown">Unconfirmed · rules only</option>
            <option value="receipts">One full capture per order</option>
            <option value="other">Other · rules only</option>
          </select>
        </label>
        <label>
          Amount unit
          <select
            disabled={busy}
            value={unit}
            onChange={(e) => {
              units(e.target.value)
              change(true)
            }}
          >
            <option value="rupees">INR rupees</option>
            <option value="paise">Paise · convert first</option>
          </select>
        </label>
        <label>
          Operator token
          <input
            autoComplete="off"
            type="password"
            disabled={busy}
            value={token}
            onChange={(e) => auth(e.target.value)}
          />
        </label>
        <button
          disabled={busy || !token.trim() || !files.orders || !files.payments}
          onClick={() => send()}
        >
          Preview CSV
        </button>
      </div>
      {busy && (
        <p role="status">
          <progress value={progress} max="100" />{' '}
          {progress === 100 ? 'Processing locally…' : progress + '% uploaded'}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {report && (
        <>
          <h3>2 · Inspect records</h3>
          {names.map((k) => {
            const f = report.files[k]
            return (
              <div key={k}>
                <h4>
                  {k} · {f.count} rows
                </h4>
                <div className="tableBox" tabIndex={0} role="region" aria-label={k + ' sample'}>
                  <table>
                    <thead>
                      <tr>
                        {f.columns.map((c, i) => (
                          <th key={c}>
                            {c}
                            <br />
                            <small>{f.types[i]}</small>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {f.sample.map((row, i) => (
                        <tr key={i}>
                          {row.map((v, j) => (
                            <td key={j}>
                              {f.bad.some(([n, c]) => n === i && c === f.columns[j]) ? (
                                <mark>{v || 'Missing'}</mark>
                              ) : (
                                v || <em>Blank</em>
                              )}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )
          })}
          <h3>3 · Map columns</h3>
          <p>
            Order ID is optional for payments. Blank links can be reconstructed if eligible orders
            exist.
          </p>
          <div className="duo">
            {names.map((k) => (
              <div key={k}>
                <h4>{k}</h4>
                {report.files[k].fields.map((f) => (
                  <label key={f}>
                    {f.replaceAll('_', ' ')}
                    <select
                      disabled={busy}
                      aria-label={k + ' ' + f}
                      value={mapping[k][f] || ''}
                      onChange={(e) => {
                        change(true)
                        map({ ...mapping, [k]: { ...mapping[k], [f]: e.target.value } })
                      }}
                    >
                      <option value="">Unmapped</option>
                      {report.files[k].columns.map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
            ))}
          </div>
          <h3>4 · Validate</h3>
          <p role="status">
            {dirty
              ? 'Import settings changed. Validate again.'
              : report.invalid
                ? report.invalid + ' problems. Showing up to 25.'
                : 'Validation passed'}
          </p>
          {!dirty && [...report.errors, ...report.warnings].map((s, i) => <p key={i}>{s}</p>)}
          <button disabled={busy || !token.trim()} onClick={() => send()}>
            Validate mapping
          </button>
          {!dirty && (
            <Compatibility
              data={report.compatibility}
              name={name.trim()}
              mode={mode}
              choose={choose}
              disabled={busy || !!report.invalid}
            />
          )}
          <h3>5 · Run analysis</h3>
          <p>
            The first report covers up to 31 UTC days. Mode applies to this import. Confirm the
            payment domain above to check receipt models.
          </p>
          <div className="tools">
            <label>
              Dataset name
              <input
                maxLength={60}
                value={name}
                disabled={busy}
                onChange={(e) => title(e.target.value)}
              />
            </label>
            <button
              disabled={dirty || busy || !!report.invalid || !token.trim() || !name.trim()}
              onClick={() => send(true)}
            >
              Import and analyze
            </button>
          </div>
        </>
      )}
      {current?.name.startsWith('CSV ·') && (
        <details>
          <summary>Remove current import</summary>
          <p>
            Archive hides this dataset and its runs from NeuroDB. Original data and audit history
            remain in PostgreSQL. Selected ID · <code>{current.id}</code>. Type{' '}
            <b>{current.name}</b> to confirm.
          </p>
          <div className="tools">
            <label>
              Confirm dataset name
              <input value={confirm} onChange={(e) => verify(e.target.value)} />
            </label>
            <button disabled={confirm !== current.name || busy || !token.trim()} onClick={archive}>
              Archive dataset
            </button>
          </div>
        </details>
      )}
    </div>
  )
}
