import { readFileSync, mkdirSync } from 'node:fs'
import { chromium } from 'playwright'
import assert from 'node:assert/strict'

const origin = process.env.NEURODB_URL || 'http://127.0.0.1:8000'
mkdirSync('artifacts/s16', { recursive: true })
const credential = readFileSync('.env', 'utf8').match(/^OPERATOR_TOKEN=(.*)$/m)[1]
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'chrome' })
const errors = []
try {
  for (const width of [1440, 768, 390]) {
    const p = await browser.newPage({ viewport: { width, height: 900 }, reducedMotion: 'reduce' })
    p.setDefaultTimeout(18000)
    p.on('pageerror', (e) => errors.push(e.message))
    p.on('request', (req) => {
      if (req.url().startsWith('http') && !req.url().startsWith(origin + '/'))
        errors.push('External request')
    })
    const button = (name) => p.getByRole('button', { name, exact: true }).first()
    const click = (name) => button(name).click()
    const shot = async (name, selector) => {
      await p
        .locator(selector)
        .first()
        .evaluate((e) => e.scrollIntoView({ block: 'center' }))
      await p.waitForTimeout(280)
      assert(
        await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        name + ' overflow ' + width,
      )
      await p.screenshot({ path: 'artifacts/s16/' + name + width + '.jpg' })
    }
    await p.goto(origin)
    await p.locator('header .ink').click()
    await click('Import CSV')
    await p.getByLabel('Operator token').fill(credential)
    const preview = async (name) => {
      await p.getByLabel('Synthetic example').selectOption(name)
      await click('Try Sample Dataset')
      await p.getByText(name + '-payments.csv', { exact: true }).waitFor()
      await click('Preview CSV')
      await p.locator('.compatibility').waitFor()
    }
    const mode = p.getByLabel('Analysis mode')
    await preview('incompatible')
    assert(await mode.locator('[value=hybrid]').isDisabled())
    await p.locator('.modelRow summary').first().press('Enter')
    await p
      .getByText(/Sub-minute timestamps/)
      .first()
      .waitFor()
    await shot('fallback', '.modelRow')
    await preview('compatible')
    const wait = p.waitForEvent('download')
    await click('Download selected payments')
    assert(readFileSync(await (await wait).path(), 'utf8').startsWith('payment_id,merchant_id'))
    await mode.selectOption('rules')
    await p.getByText(/Rules only · Deterministic/).waitFor()
    await mode.selectOption('hybrid')
    await shot('compatibility', '.compatibility')
    await p.locator('.drift summary').click()
    await shot('drift', '.drift table')
    const name = 'S16 check ' + width + ' ' + Date.now()
    await p.getByLabel('Dataset name', { exact: true }).fill(name)
    const result = p.waitForResponse(
      (r) => r.url() === origin + '/api/v1/runs' && r.request().method() === 'POST',
    )
    await click('Import and analyze')
    const run = await (await result).json()
    assert.equal(run.compatibility.name, name)
    assert.equal(run.compatibility.active.length, 2)
    await p.locator('.outliers summary').press('Enter')
    await click('Explain anomaly')
    await p.locator('.outliers .shapSheet').waitFor()
    await shot('forest', '.outliers .shapSheet')
    await p.locator('.outliers summary').click()
    await click('Analyze payments')
    await click('Explore relationships')
    await p.locator('.map canvas').first().waitFor()
    await p.getByLabel('Payment or order ID').fill(Object.keys(run.compatibility.groups)[0])
    await click('Search')
    await click('Explain prediction')
    await p.locator('.duo .shapSheet').nth(1).waitFor()
    await shot('pair', '.duo .shapSheet')
    await click('Import CSV')
    await p.getByLabel('Operator token').fill(credential)
    await p.getByText('Remove current import').click()
    await p.getByLabel('Confirm dataset name').fill('CSV · ' + name)
    await click('Archive dataset')
    await p.getByText('₹10,000', { exact: true }).first().waitFor()
    await p.close()
    console.log(
      width,
      'CSV download, disabled hybrid, automatic check, rules, hybrid, drift, anomaly and candidate SHAP, archive passed',
    )
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}
