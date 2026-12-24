import assert from 'node:assert/strict'
import { mkdir, readFile } from 'node:fs/promises'

const dir = '../../artifacts/s09/'
const pct = (x) => (100 * x).toFixed(1) + '%'
const amount = (n) => '₹' + (n / 100).toLocaleString('en-IN')

export async function checkEvidence(p, width, photo, audit) {
  const view = p.locator('.blindResults')
  const summary = await readFile(new URL('./src/evidence.local.json', import.meta.url), 'utf8').then(
    JSON.parse,
    () => null,
  )
  if (!summary) {
    assert.equal(await view.count(), 0)
    return
  }
  await mkdir(dir, { recursive: true })
  const link = (ext) => view.locator('a[href$=".' + ext + '"]')
  const data = await p.request
    .get(new URL(await link('json').getAttribute('href'), p.url()).href)
    .then((r) => r.json())
  for (const key of Object.keys(summary)) assert.deepEqual(data[key], summary[key])
  const csv = await p.request
    .get(new URL(await link('csv').getAttribute('href'), p.url()).href)
    .then((r) => r.text())
  assert(csv.startsWith('experiment_id,recorded_utc,commit'))
  for (const n of [0, 3, 1]) {
    await view.locator('.budgetPick select').selectOption(String(n))
    for (const row of data.policies.filter((r) => r.budget === n)) {
      const card = view.locator('[data-policy="' + row.policy + '"]')
      assert.equal(await card.locator('strong').innerText(), pct(row.reduction))
      assert((await card.innerText()).includes(pct(row.unresolved) + ' unresolved'))
      assert(csv.includes(',' + row.policy + '-' + n + ','))
    }
  }
  await view.evaluate((node) => node.scrollIntoView({ block: 'start' }))
  await photo(p, '../s09/policies-' + width)
  await view.locator('summary').first().focus()
  await p.keyboard.press('Enter')
  for (const world of data.evidence.worlds) {
    assert((await view.innerText()).includes(amount(world.total_paise)))
    assert(csv.includes(',total_paise,' + world.total_paise + ',INR paise,'))
  }
  await view.locator('.modelEvidence summary').click()
  for (const task of new Set(data.comparison.map((r) => r.task))) {
    await view.locator('.modelEvidence select').selectOption(task)
    const values = await view.locator('.resultMetric b').allTextContents()
    const key =
      task === 'runtime' ? 'mae_ms' : task === 'anomaly' || task === 'amount' ? 'recall' : 'mrr'
    assert.deepEqual(
      values,
      data.comparison
        .filter((r) => r.task === task)
        .map(
          (r) =>
            r.means[key].toFixed(4) + ' ± ' + r.sd[key].toFixed(4) + (task === 'runtime' ? ' ms' : ''),
        ),
    )
  }
  await view.locator('.modelEvidence').evaluate((node) => node.scrollIntoView({ block: 'center' }))
  await photo(p, '../s09/comparison-' + width)
  await audit(p)
  const popup = p.waitForEvent('popup')
  await link('html').click()
  const report = await popup
  await report.waitForLoadState()
  const endpoints = await report
    .locator('[data-paise]')
    .evaluateAll((nodes) => nodes.map((n) => Number(n.dataset.paise)))
  assert.deepEqual(
    endpoints,
    data.evidence.worlds.map((w) => w.total_paise),
  )
  for (const assumption of data.evidence.assumptions)
    assert((await report.locator('body').innerText()).includes(assumption))
  assert.equal(await report.locator('svg').count(), 12)
  await photo(report, '../s09/report-' + width)
  if (width === 1440) {
    await report.evaluate(() => {
      window.print = () => {
        window.requested = true
      }
    })
    await report.getByRole('button', { name: 'Print / Save PDF' }).click()
    assert(await report.evaluate(() => window.requested))
    const pdf = await report.pdf({
      path: dir + 'NeuroDB-' + data.id + '.pdf',
      format: 'A4',
      preferCSSPageSize: true,
      printBackground: true,
    })
    assert.equal(pdf.toString('latin1').match(/\/Type\s*\/Page\b/g)?.length, 4)
  }
  await report.close()
  console.log('T26 audited policies, model metrics, INR, CSV and printable evidence', width)
}

export async function checkRunExport(p) {
  const download = p.waitForEvent('download')
  await p.locator('.evidenceLink').click()
  const file = await download
  const bundle = JSON.parse(await readFile(await file.path(), 'utf8'))
  const result = bundle.run.conditional
  assert.equal(
    await p.locator('.proof h3').innerText(),
    amount(result.min_paise) + ' – ' + amount(result.max_paise),
  )
  assert.deepEqual(bundle.assumptions, result.assumptions)
  assert.equal(bundle.findings.length, await p.locator('.finding').count())
  assert(file.suggestedFilename().includes(bundle.run.id))
  assert((await p.locator('.proof').innerText()).includes(bundle.engine_revision))
}
