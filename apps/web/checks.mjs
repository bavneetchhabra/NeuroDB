import { checkEvidence, checkRunExport } from './evidence-checks.mjs'
import assert from 'node:assert/strict'
import { mkdir, readFile } from 'node:fs/promises'
import { chromium } from 'playwright'
import { PNG } from 'pngjs'
import { AxeBuilder } from '@axe-core/playwright'

const dir = '../../artifacts/s07/'
await mkdir(dir, { recursive: true })
await mkdir('../../artifacts/s08/', { recursive: true })
const url = process.env.NEURODB_PREVIEW === '1' ? 'http://127.0.0.1:8007' : 'http://127.0.0.1:8000'
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'chrome' })
const errors = []

async function boot(width, height, options = {}) {
  const context = await browser.newContext({
    viewport: { width, height },
    reducedMotion: 'reduce',
    hasTouch: width < 900,
    ...options,
  })
  const page = await context.newPage()
  page.setDefaultTimeout(6500)
  page.on('pageerror', (error) => errors.push(error.message))
  return page
}
async function loaded(p) {
  await p.goto(url)
  await p.evaluate(() => document.fonts.ready)
  await p.waitForTimeout(150)
}
async function photo(p, name) {
  await p.waitForTimeout(180)
  assert(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    'horizontal overflow',
  )
  await p.screenshot({ path: dir + name + '.jpg', quality: 92 })
}
async function audit(p) {
  const { violations } = await new AxeBuilder({ page: p })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa'])
    .analyze()
  for (const v of violations) errors.push([v.id, v.nodes.map((x) => x.target.join(' ')).join(', ')])
}
function luminance(r, g, b) {
  const [red, green, blue] = [r, g, b]
    .map((x) => x / 255)
    .map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue
}
// Sample the rendered gradient under the intro without antialiased glyphs.
async function contrast(p) {
  const text = p.locator('.intro p')
  const { x, y, width, height } = await text.boundingBox()
  const fg = await text.evaluate((n) => getComputedStyle(n).color)
  const a = luminance(...fg.match(/\d+/g).map(Number))
  const style = await p.addStyleTag({ content: '.intro p{visibility:hidden}' })
  const png = PNG.sync.read(await p.screenshot({ clip: { x, y, width, height } }))
  await style.evaluate((n) => n.remove())
  let min = Infinity
  for (let i = 0; i < png.data.length; i += 4) {
    const b = luminance(...png.data.subarray(i, i + 3))
    min = Math.min(min, (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05))
  }
  return min
}
async function drag(p, width) {
  const lens = p.locator('.lens')
  assert.match(await lens.getAttribute('class'), /optical/)
  const box = await lens.boundingBox(),
    heading = await p.locator('h1').boundingBox()
  const x = box.x + box.width / 2,
    y = box.y + box.height / 2
  const tx = Math.floor(width * 0.423),
    ty = Math.floor(heading.y + heading.height * 0.29)
  const before = PNG.sync.read(await p.screenshot())
  if (width === 1440) {
    await p.mouse.move(x, y)
    await p.mouse.down()
    await p.mouse.move(tx, ty, { steps: 12 })
    await p.mouse.up()
  } else {
    const session = await p.context().newCDPSession(p)
    for (const [type, touchPoints] of [
      ['touchStart', [{ x, y }]],
      ['touchMove', [{ x: tx, y: ty }]],
      ['touchEnd', []],
    ]) {
      await session.send('Input.dispatchTouchEvent', { type, touchPoints })
    }
    await session.detach()
  }
  await photo(p, 'drag-' + width)
  const moved = await lens.boundingBox()
  assert(Math.abs(moved.x + box.width / 2 - tx) < 2)
  const after = PNG.sync.read(await p.screenshot())
  // Detect letter edges crossing the light/dark threshold inside the lens.
  let changes = 0,
    outside = 0
  for (let row = 0; row < before.height; row++) {
    for (let col = 0; col < width; col++) {
      const inside = Math.hypot(col - tx, row - ty) < box.width * 0.4
      if (!inside && col > width * 0.14) continue
      const i = (row * width + col) * 4
      if (before.data[i + 2] < 95 !== after.data[i + 2] < 95) inside ? changes++ : outside++
    }
  }
  console.log('Lens', width, 'changed text pixels', changes, 'outside sample', outside)
  assert(changes > 90 && outside === 0)
  await lens.focus()
  assert(await lens.evaluate((n) => n === document.activeElement))
  await p.keyboard.press('ArrowRight')
  assert((await lens.boundingBox()).x > moved.x)
  await p.keyboard.press('Home')
  assert(Math.abs((await lens.boundingBox()).x - box.x) < 1)
}
try {
  for (const [width, height] of [
    [1440, 900],
    [768, 1024],
    [390, 844],
  ]) {
    const p = await boot(width, height)
    await loaded(p)
    const el = (s) => p.locator(s)
    const click = (s) => el(s).click()
    const result = async (value) =>
      p.locator('.results').getByText(value, { exact: true }).first().waitFor()
    await photo(p, 'hero-' + width)
    assert.equal(await el('.light').evaluate((n) => getComputedStyle(n).animationName), 'none')
    await p.keyboard.press('Tab')
    assert(
      await el('.brand').evaluate(
        (e) => e.matches(':focus-visible') && getComputedStyle(e).outlineStyle !== 'none',
      ),
    )
    await drag(p, width)
    for (const name of ['Sunset', 'Ocean', 'Candy', 'Midnight', 'Forest', 'Aurora']) {
      const radio = p.getByRole('radio', { name })
      await radio.check()
      await p.reload()
      await p.evaluate(() => document.fonts.ready)
      assert(await radio.isChecked())
      assert.equal(await el('html').getAttribute('data-theme'), name)
      const ratio = await contrast(p)
      console.log(name, 'minimum intro contrast', ratio.toFixed(2))
      assert(ratio >= 4.5)
      await photo(p, 'theme-' + name + '-' + width)
    }
    await p.getByRole('radio', { name: 'Aurora' }).focus()
    await p.keyboard.press('ArrowRight')
    assert(await p.getByRole('radio', { name: 'Sunset' }).isChecked())
    await p.keyboard.press('ArrowLeft')
    const reveals = []
    p.on('request', (r) => {
      if (r.url().includes('/challenge') && r.method() === 'POST') reveals.push(r.postDataJSON())
    })
    const start = p.waitForResponse((r) => r.url().endsWith('/challenge'))
    await click('.actions .ink')
    const packet = await (await start).json()
    assert.deepEqual(Object.keys(packet).sort(), [
      'choices',
      'city',
      'observed_paise',
      'reason',
      'seed',
      'state',
    ])
    assert(packet.choices.every((c) => Object.keys(c).sort().join() === 'amount_paise,payment_id'))
    const tickets = el('.ticket')
    const hidden = async () => {
      await tickets.first().waitFor()
      assert.equal(await tickets.count(), 2)
      assert.doesNotMatch(
        await el('.game').innerText(),
        /O[2-5]|suggested|guarantee|11,600|11,000/i,
      )
      // Compare both neutral cards with neither hovered after layout changes.
      await p.mouse.move(0, 0)
      const looks = await tickets.evaluateAll((nodes) =>
        nodes.map((n) => {
          const s = getComputedStyle(n)
          return [n.clientWidth, n.clientHeight, s.background, s.boxShadow, s.color, s.fontWeight]
        }),
      )
      assert.deepEqual(looks[0], looks[1])
    }
    await hidden()
    assert.deepEqual(reveals, [])
    await photo(p, 'challenge-' + width)
    await audit(p)
    await p.keyboard.press('Tab')
    assert(await tickets.first().evaluate((n) => n.matches(':focus-visible')))
    await p.keyboard.press('Enter')
    await el('.comparisons').waitFor()
    assert.deepEqual(reveals, [{ payment_id: 'P2', mode: 'demo' }])
    const comparisons = el('.outcome')
    assert.match(
      await comparisons.first().innerText(),
      /P2 → O2[\s\S]+₹11,000 – ₹11,600[\s\S]+Uncertainty left\s*₹600/,
    )
    assert.match(
      await comparisons.last().innerText(),
      /P3 → O4[\s\S]+₹11,600[\s\S]+Uncertainty left\s*₹0/,
    )
    assert.deepEqual(await el('.changed span:first-child').allTextContents(), [
      'P3 → O5',
      'P3 → O4',
    ])
    assert.match(await el('.reason').innerText(), /O2 and O3 are both in Pune/)
    await photo(p, 'comparison-' + width)
    await audit(p)
    await el('.witnesses').evaluate((n) => n.scrollIntoView({ block: 'center' }))
    await photo(p, 'worlds-' + width)
    await click('.game summary')
    await p.getByText('For each receipt, take', { exact: false }).waitFor()
    await click('.replay')
    await hidden()
    await p.keyboard.press('Tab')
    await p.keyboard.press('Tab')
    assert(await tickets.last().evaluate((n) => n.matches(':focus-visible')))
    await p.keyboard.press('Space')
    await el('.comparisons').waitFor()
    assert.deepEqual(await el('.afterRange').allTextContents(), ['₹11,600', '₹11,600'])
    await click('.alternates .pill')
    await p.getByText('Hypothetical receipt', { exact: false }).waitFor()
    assert.deepEqual(await el('.afterRange').allTextContents(), ['₹11,000', '₹11,000'])
    await photo(p, 'hypothetical-' + width)
    await click('.alternates .link')
    await p.getByText('Demo receipt', { exact: false }).waitFor()
    assert.deepEqual(await el('.afterRange').allTextContents(), ['₹11,600', '₹11,600'])
    await click('.blind')
    await tickets.nth(3).waitFor()
    const blind = await tickets.allInnerTexts()
    await photo(p, 'blind-' + width)
    await tickets.first().click()
    await el('.comparisons').waitFor()
    const outcome = await el('.comparisons').innerText()
    await click('.replay')
    await tickets.nth(3).waitFor()
    assert.deepEqual(await tickets.allInnerTexts(), blind)
    await tickets.first().click()
    await el('.comparisons').waitFor()
    assert.equal(await el('.comparisons').innerText(), outcome)
    await click('.blind')
    await tickets.nth(3).waitFor()
    assert.notDeepEqual(await tickets.allInnerTexts(), blind)
    await tickets.last().click()
    await el('.comparisons').waitFor()
    await photo(p, 'blind-result-' + width)
    await p.getByRole('button', { name: 'Use report case' }).click()
    await hidden()
    await click('.exitGame')
    await result('₹10,000')
    console.log('Challenge keyboard, replay, O4, O5 and two blind seeds passed', width)
    await click('.brand')
    await click('.actions .glass')
    await result('₹10,000')
    await result('₹1,600')
    if (width === 390) {
      const menu = el('.drawerTrigger')
      const dialog = p.getByRole('dialog', { name: 'Workspace navigation' })
      await menu.focus()
      await p.keyboard.press('Enter')
      await dialog.waitFor()
      assert.equal(await dialog.locator('[aria-pressed=true]').count(), 1)
      await photo(p, 'drawer-' + width)
      await audit(p)
      await p.keyboard.press('Escape')
      await dialog.waitFor({ state: 'hidden' })
      assert(await menu.evaluate((n) => n === document.activeElement))
      await menu.tap()
      await dialog.getByRole('button', { name: 'Close menu' }).tap()
      await dialog.waitFor({ state: 'hidden' })
      await menu.tap()
      await p.touchscreen.tap(375, 420)
      await dialog.waitFor({ state: 'hidden' })
      await menu.tap()
      await p.setViewportSize({ width: 768, height: 1024 })
      await menu.waitFor({ state: 'detached' })
      await p.setViewportSize({ width, height })
      await menu.waitFor()
      assert.equal(await menu.getAttribute('aria-expanded'), 'false')
      await menu.press('Enter')
      await dialog.getByRole('button', { name: 'Research' }).press('Enter')
      await dialog.waitFor({ state: 'hidden' })
      console.log('Drawer touch, Escape, focus return, rotation and keyboard selection passed')
    } else await p.getByRole('button', { name: 'Research', exact: true }).click()
    await el('.research').waitFor()
    assert.equal(await el('.source').count(), 5)
    let published
    if (await el('.researchSeed select').count()) {
      published = JSON.parse(
        await readFile(new URL('./src/research.local.json', import.meta.url), 'utf8'),
      )
      for (const seed of ['73', '101', '42']) {
        await el('.researchSeed select').selectOption(seed)
        const cards = el('.source')
        for (const [index, source] of ['synthetic', 'olist', 'rel-f1'].entries()) {
          const actual = await cards.nth(index).locator('.splitCounts strong').allTextContents()
          const expected = published.cohorts[seed][source].splits
          assert.deepEqual(
            actual,
            ['train', 'validation', 'test'].map((k) => expected[k].toLocaleString('en-US')),
          )
        }
      }
      if (published.salt) {
        const source = el('.source').nth(3)
        const { train, validation, items } = published.salt
        const text = await source.innerText()
        assert.match(text, /Official test excluded/)
        assert(text.includes((train + validation).toLocaleString('en-US') + ' documents'))
        assert(text.includes(items.toLocaleString('en-US') + ' line items'))
        assert.deepEqual(
          await source.locator('.splitCounts strong').allTextContents(),
          [train, validation].map((n) => n.toLocaleString('en-US')),
        )
        await source.evaluate((n) => n.scrollIntoView({ block: 'center' }))
        await photo(p, 'salt-source-' + width)
      } else {
        assert.match(await el('.source').nth(3).innerText(), /Gated/)
        await el('.saltAccess summary').click()
        assert.match(await el('.saltAccess').innerText(), /make salt/)
        await el('.saltAccess summary').click()
      }
    }
    const fitted = await readFile(new URL('./src/models.local.json', import.meta.url), 'utf8').then(
      JSON.parse,
      (e) => {
        if (e.code !== 'ENOENT') throw e
      },
    )
    if (fitted) {
      await p.getByText('Run ' + fitted.id, { exact: true }).waitFor()
      const graph = await readFile(new URL('./src/graph.local.json', import.meta.url), 'utf8').then(
        JSON.parse,
        (e) => {
          if (e.code !== 'ENOENT') throw e
        },
      )
      if (graph?.s07 === fitted.id) {
        for (const seed of ['73', '101', '42']) {
          await el('.researchSeed select').selectOption(seed)
          for (const row of graph.records.filter((r) => String(r.seed) === seed)) {
            const panel = el('[data-graph="' + row.source + '"]')
            const choice = graph.selection[row.source]
            assert.equal(
              await panel.locator('.fitBar strong').last().innerText(),
              choice.means.graph.mrr.toFixed(4),
            )
            assert.match(
              await panel.locator('.modelFlag b').innerText(),
              new RegExp(
                { graph: 'GraphSAGE', xgboost: 'XGBoost', baseline: 'Nearest time|Recent team' }[
                  choice.default
                ],
              ),
            )
            await panel.locator('summary').first().focus()
            await p.keyboard.press('Enter')
            const stats = panel.locator('.fitMetrics').last()
            await stats.waitFor()
            assert((await stats.innerText()).includes(row.scores.graph.mrr.toFixed(4)))
            await p.keyboard.press('Enter')
            await panel.locator('summary').last().focus()
            await p.keyboard.press('Enter')
            await panel.locator('svg').waitFor()
            assert.equal(await panel.locator('tbody tr').count(), row.history.length)
            assert.equal(
              await panel.locator('.selectedEpoch td').nth(1).innerText(),
              row.scores.graph.mrr.toFixed(4),
            )
            if (seed === '42' && row.source === 'synthetic') {
              await panel.evaluate((n) => n.scrollIntoView({ block: 'start' }))
              await photo(p, '../s08/graph-' + width)
              await audit(p)
            }
            await p.keyboard.press('Enter')
          }
        }
      } else assert.match(await el('.research').innerText(), /GraphSAGE comparison pending/)
      for (const record of fitted.records.filter(
        (r) => r.task === 'runtime' && r.state === 'complete',
      )) {
        const card = el('[data-fit="runtime-' + record.source + '"]')
        assert.equal(
          await card.locator('.fitBar strong').last().innerText(),
          record.scores.xgboost.mae_ms.toFixed(4) + ' ms',
        )
        assert.match(await card.innerText(), /validation measurements/)
        if (record.source === 'salt') {
          assert(published?.salt, 'SALT model requires verified document counts')
          await card.locator('summary').first().focus()
          await p.keyboard.press('Enter')
          assert.equal(await card.locator('.fitMetrics').count(), 3)
          await card.evaluate((n) => n.scrollIntoView({ block: 'center' }))
          await photo(p, 'salt-model-' + width)
          await p.keyboard.press('Enter')
        }
        if (record.source === 'olist') {
          await card.evaluate((n) => n.scrollIntoView({ block: 'center' }))
          await photo(p, 'real-runtime-' + width)
        }
      }
      const runtime = el('[data-fit="runtime-synthetic"]')
      if (fitted.records.find((r) => r.task === 'runtime')?.state === 'complete') {
        const result = fitted.records.find((r) => r.task === 'runtime')
        assert.match(await runtime.innerText(), new RegExp(result.scores.xgboost.mae_ms.toFixed(4)))
        await runtime.locator('summary').last().focus()
        await p.keyboard.press('Enter')
        await runtime.locator('svg').waitFor()
        await runtime.evaluate((n) => n.scrollIntoView({ block: 'center' }))
        await photo(p, 'training-' + width)
        await p.keyboard.press('Enter')
      }
      await el('.research').evaluate((n) => n.scrollIntoView())
    } else assert.match(await el('.research').innerText(), /No training runs published/)
    await photo(p, 'research-' + width)
    await audit(p)
    await checkEvidence(p, width, photo, audit)
    await click('.research button')
    await result('₹10,000')
    await el('#reports').evaluate((n) => n.scrollIntoView())
    assert.match(await el('.modelFlag').innerText(), /Rules only|Rules \+ XGBoost/)
    await photo(p, 'workspace-' + width)
    assert(
      (await el('.palette').boundingBox()).y >=
        (await el('.window').boundingBox()).y + (await el('.window').boundingBox()).height,
    )
    await audit(p)
    await el('.analysisToggle button').focus()
    await p.keyboard.press('Enter')
    await el('.proof h3').waitFor()
    assert.equal(await el('.proof h3').innerText(), '₹11,000 – ₹11,600')
    assert.equal(await el('.finding').count(), 3)
    await checkRunExport(p)
    assert.equal(await el('.branches li').count(), 4)
    if ((await el('.modelFlag').innerText()).includes('XGBoost')) {
      assert.equal(await el('.branches li').filter({ hasText: 'Model rank' }).count(), 4)
    }
    await el('.proof').evaluate((n) => n.scrollIntoView())
    await photo(p, 'evidence-' + width)
    await el('.finding summary').nth(1).click()
    await el('.finding')
      .nth(1)
      .evaluate((n) => n.scrollIntoView({ block: 'center' }))
    await photo(p, 'choices-' + width)
    await el('.finding summary').nth(1).click()
    await el('.proof summary').first().click()
    await p.getByText('P2 · 2 of 2 combinations feasible').waitFor()
    await el('.proof summary').first().click()
    await click('.switcher button:last-child')
    assert.equal(await el('.worlds tbody tr').count(), 4)
    assert.deepEqual(
      await el('.worlds tbody td:last-child').allTextContents(),
      Array(4).fill('₹12,000'),
    )
    await el('.worlds').evaluate((n) => n.scrollIntoView({ block: 'center' }))
    await photo(p, 'mappings-' + width)
    assert(await el('.worlds').evaluate((n) => n.scrollWidth <= n.clientWidth))
    await audit(p)
    await click('.switcher button:first-child')
    await click('.analysisToggle button')
    await result('₹10,000')
    await click('.views button:last-child')
    assert.match(await el('pre').innerText(), /city=:city/)
    assert.equal(await el('pre').evaluate((n) => n.isContentEditable), false)
    await click('.views button:first-child')
    const select = async (i) => {
      if (width === 390) {
        await el('.drawerTrigger').tap()
        await el('.workspaceDrawer')
          .getByRole('button', { name: new RegExp('^Q' + i) })
          .tap()
      } else
        await el('aside button')
          .nth(i - 1)
          .click()
    }
    await select(2)
    await result('₹800')
    await photo(p, 'cities-' + width)
    await click('.analysisToggle button')
    await p.getByText('₹400 – ₹1,000').waitFor()
    await el('.proof').evaluate((n) => n.scrollIntoView())
    await photo(p, 'cities-proof-' + width)
    await click('.analysisToggle button')
    await select(3)
    await result('P5')
    await photo(p, 'ledger-' + width)
    await click('.analysisToggle button')
    await p.getByText('Possible · Bengaluru or Pune').waitFor()
    await el('.proof').evaluate((n) => n.scrollIntoView())
    await photo(p, 'ledger-proof-' + width)
    await click('.analysisToggle button')
    assert(await el('.tableBox').evaluate((n) => n.scrollWidth <= n.clientWidth))
    if (width === 390) {
      await el('.results').scrollIntoViewIfNeeded()
      await photo(p, 'payments-' + width)
    }
    await click('.views button:last-child')
    assert.match(await el('pre').innerText(), /merchant=:merchant/)
    await photo(p, 'sql-' + width)
    if (width === 1440) {
      await click('nav button:first-child')
      await result('₹10,000')
      await el('form select').selectOption('Bengaluru')
      await click('form button')
      await result('₹800')
      await click('.startGame')
      await hidden()
      await tickets.last().click()
      await el('.comparisons').waitFor()
      assert.deepEqual(await el('.afterRange').allTextContents(), ['₹400', '₹400'])
      await click('.exitGame')
      await result('₹800')
      const dates = el('input[type=date]')
      await dates.last().fill('2026-11-12')
      assert(await el('form button').isDisabled())
      await dates.first().fill('2026-11-11')
      await click('form button')
      await result('No linked payments for these filters.')
      await click('.startGame')
      await p.getByText('No ambiguous payments', { exact: false }).waitFor()
      await click('.exitGame')
      await click('.analysisToggle button')
      await p.getByText('No captures in this interval.', { exact: false }).waitFor()
      await click('.analysisToggle button')
      await dates.first().fill('2026-11-12')
      await dates.last().fill('2026-11-13')
      await click('nav button:nth-child(2)')
      await result('₹800')
      await click('nav button:last-child')
      await result('P1')
      const saved = await p.request.get(
        await el('.resultHead a')
          .getAttribute('href')
          .then((path) => url + path),
      )
      assert.equal((await saved.json()).request.template, 'Q3')
    }
    await click('.brand')
    await click('.actions .glass')
    await click('.views button:last-child')
    await el('pre').waitFor()
    await click('.brand')
    await click('.scroll')
    await el('.results').waitFor()
    await click('.brand')
    await click('header .ink')
    await el('.results').waitFor()
    await p.context().close()
  }
  const p = await boot(1440, 900, { reducedMotion: 'no-preference' })
  await p.addInitScript(() => {
    const test = CSS.supports.bind(CSS)
    CSS.supports = (...args) => args[0] !== 'backdrop-filter' && test(...args)
  })
  await loaded(p)
  await p.locator('.lens.frosted').waitFor()
  await p.waitForTimeout(900)
  const start = await p.locator('.light').evaluate((n) => getComputedStyle(n).transform)
  await photo(p, 'fallback')
  assert.notEqual(start, await p.locator('.light').evaluate((n) => getComputedStyle(n).transform))
  await p.emulateMedia({ reducedMotion: 'reduce' })
  // Force UI states without altering the seeded database.
  let attempt = 0
  await p.route('**/datasets?*', async (route) => {
    attempt++
    if (attempt === 1)
      return route.fulfill({ status: 503, json: { message: 'Database is not ready.' } })
    if (attempt === 2) return route.fulfill({ json: [] })
    const rows = await (await route.fetch()).json()
    return route.fulfill({ json: [...rows, { ...rows[0], id: crypto.randomUUID() }] })
  })
  await p.locator('.actions .glass').click()
  await p.getByRole('alert').waitFor()
  await p.getByRole('button', { name: 'Retry', exact: true }).click()
  await p.getByText('No datasets yet.', { exact: false }).waitFor()
  await p.getByRole('button', { name: 'reload', exact: true }).click()
  await p.locator('.results').waitFor()
  await p.route('**/runs?*', (route) =>
    route.fulfill({ json: { cities: [], merchants: [], sql: {} } }),
  )
  await p.locator('.fixture select').selectOption({ index: 1 })
  await p.getByText('This dataset has no available', { exact: false }).waitFor()
  await p.unroute('**/runs?*')
  let done
  const gate = new Promise((resolve) => {
    done = resolve
  })
  await p.route('**/runs', async (route) => {
    await gate
    await route.fulfill({ status: 503, json: { message: 'Unavailable' } })
  })
  await p.locator('.fixture select').selectOption({ index: 0 })
  await p.getByText('Reading snapshot…').waitFor()
  done()
  await p.getByRole('alert').waitFor()
  await p.unroute('**/runs')
  await p.getByRole('button', { name: 'Retry', exact: true }).click()
  await p.locator('.results').waitFor()
  await p.route('**/scenarios?*', (route) =>
    route.fulfill({ status: 503, json: { message: 'Try again' } }),
  )
  await p.locator('.analysisToggle button').click()
  await p.getByRole('alert').waitFor()
  await p.unroute('**/scenarios?*')
  await p.route('**/scenarios?*', async (route) => {
    const { conditional, ...rest } = await (await route.fetch()).json()
    await route.fulfill({
      json: {
        ...rest,
        state: 'too_large',
        conditional: undefined,
        conflicts: ['combination_limit'],
        scenarios: [],
      },
    })
  })
  await p.getByRole('button', { name: 'Retry', exact: true }).click()
  await p.getByText('Search limit reached').waitFor()
  assert.equal(await p.locator('.estimate,.worlds').count(), 0)
  await p.locator('.analysisToggle button').click()
  await p.locator('.amount').waitFor()
  // Challenge should recover from a failed reveal and close safely on unreadable evidence.
  await p.route('**/challenge', (route) =>
    route.request().method() === 'GET'
      ? route.continue()
      : route.fulfill({ status: 503, json: { message: 'Retry this check' } }),
  )
  await p.locator('.startGame').click()
  await p.locator('.ticket').first().click()
  await p.getByRole('alert').waitFor()
  assert.equal(await p.locator('.comparisons').count(), 0)
  await p.unroute('**/challenge')
  await p.getByRole('button', { name: 'Retry' }).click()
  await p.locator('.comparisons').waitFor()
  await p.locator('.replay').click()
  await p.locator('.ticket').first().waitFor()
  await p.route('**/challenge', (route) =>
    route.fulfill({
      json: { state: 'unresolved', reason: 'unreadable_receipt', hypothetical: false },
    }),
  )
  await p.locator('.ticket').last().click()
  await p.getByText('There is no readable receipt', { exact: false }).waitFor()
  assert.equal(await p.locator('.comparisons,.witnesses').count(), 0)
  await p.unroute('**/challenge')
  await p.locator('.replay').click()
  await p.locator('.ticket').first().waitFor()
  await p.evaluate(() => (document.documentElement.dataset.theme = 'Midnight'))
  await photo(p, 'challenge-dark')
  await p.locator('.ticket').first().click()
  await p.locator('.comparisons').waitFor()
  await audit(p)
  assert.deepEqual(errors, [])
  console.log('Browser checks passed')
} finally {
  await browser.close()
}
