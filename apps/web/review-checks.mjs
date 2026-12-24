import { chromium } from 'playwright'
import { AxeBuilder } from '@axe-core/playwright'
import assert from 'node:assert/strict'
import { readFile, mkdir } from 'node:fs/promises'

const dir = '../../artifacts/s05/'
await mkdir(dir, { recursive: true })
const token = (await readFile('../../.env', 'utf8')).match(/^REVIEWER_TOKEN=(.+)$/m)[1]
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'chrome' })
try {
  for (const [width, height] of [
    [1440, 900],
    [768, 1024],
    [390, 844],
  ]) {
    const context = await browser.newContext({
      viewport: { width, height },
      reducedMotion: 'reduce',
      hasTouch: width < 900,
    })
    const p = await context.newPage()
    p.setDefaultTimeout(7000)
    const errors = []
    p.on('pageerror', (e) => errors.push(e.message))
    const el = (s) => p.locator(s)
    const field = (name) =>
      ['Decision', 'Order', 'Finding', 'Restore from'].includes(name)
        ? p.getByRole('combobox', { name, exact: true })
        : p.getByLabel(name, { exact: true })
    const select = async (name, value) => field(name).selectOption(value)
    const press = async (selector) => {
      await el(selector).focus()
      await p.keyboard.press('Enter')
    }
    async function open(name) {
      await el('.views').getByRole('button', { name, exact: true }).press('Enter')
    }
    async function check(name, selector) {
      await el(selector).evaluate((n) => n.scrollIntoView({ block: 'start' }))
      await p.waitForTimeout(180)
      assert(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      await p.screenshot({ path: dir + name + '-' + width + '.jpg', quality: 92 })
      const { violations } = await new AxeBuilder({ page: p })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21aa'])
        .analyze()
      assert.deepEqual(
        violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
        [],
      )
    }
    async function send(reason) {
      await field('Reason').fill(reason)
      await field('Reviewer token').fill(token)
      await press('.sendDecision')
      await el('.reviewNotice').waitFor()
      await el('.results').waitFor()
    }
    await p.goto('http://127.0.0.1:8015')
    await press('.actions .glass')
    await el('.results').waitFor()
    await press('.startGame')
    await el('.ticket').first().waitFor()
    await el('.ticket').last().press('Enter')
    await el('.comparisons').waitFor()
    await press('.exitGame')
    await el('.results').waitFor()
    const initial = await el('.resultHead a').getAttribute('href')
    if (width === 390) {
      await el('.drawerTrigger').press('Enter')
      await p.getByRole('dialog').getByRole('button', { name: 'Review' }).press('Enter')
      await el('.proposal').waitFor()
      await press('.deskBar button:last-child')
      await p.getByRole('heading', { name: 'Version timeline' }).waitFor()
      await press('.deskBar button:last-child')
      await el('.proposal').waitFor()
      await press('.deskBar button:first-child')
      await el('.results').waitFor()
    }
    await open('Review')
    if (width === 1440) {
      await select('Decision', 'defer')
      await field('Reason').fill('Stale report check')
      await field('Reviewer token').fill(token)
      await p.route(
        '**/review',
        (r) => r.fulfill({ status: 409, json: { code: 'stale_head', message: 'Report changed' } }),
        { times: 1 },
      )
      await press('.sendDecision')
      await p.getByRole('button', { name: 'Reload latest report' }).press('Enter')
      await el('.results').waitFor()
      await open('Review')
    }
    await select('Decision', 'defer')
    await send('Need a second look')
    await open('Review')
    await select('Decision', 'reject')
    await send('No reliable receipt')
    await open('Review')
    await field('Finding').selectOption({ index: 1 })
    await select('Decision', 'approve')
    await select('Order', 'O4')
    assert.match(await el('.proposal').innerText(), /₹10,600/)
    await field('Evidence reference').fill('classroom-slip')
    await field('Reason').fill('Matched the Pune order')
    await check('proposal', '.desk')
    const ids = []
    await p.route('**/review', async (route) => {
      ids.push(route.request().postDataJSON().request_id)
      if (ids.length === 1) {
        await route.fetch()
        await route.abort()
      } else await route.continue()
    })
    await field('Reviewer token').fill(token)
    await press('.sendDecision')
    await el('.decision [role=alert]').waitFor()
    await press('.sendDecision')
    await el('.results').getByText('₹10,600', { exact: true }).waitFor()
    assert.equal(ids.length, 2)
    assert.equal(ids[0], ids[1])
    await p.unroute('**/review')
    const old = await (await p.request.get(new URL(initial, p.url()).href)).json()
    assert.equal(old.observed_rows[0].total_paise, 1000000)
    await open('Timeline')
    await press('.compare')
    await el('.snapshot').nth(1).waitFor()
    assert.match(await el('.snapshots').innerText(), /₹10,600/)
    await check('timeline', 'section.reviewSheet:first-of-type')
    await check('restore', '.decision')
    await send('Reproduce original join')
    await el('.results').getByText('₹10,000', { exact: true }).waitFor()
    await open('Review')
    await field('Finding').selectOption({ index: 2 })
    await select('Decision', 'approve')
    await field('Evidence reference').fill('provider-retry')
    await send('Same provider reference')
    await open('Timeline')
    await field('Restore from').selectOption('0')
    await send('Return to the original fixture')
    await el('.results').getByText('₹10,000', { exact: true }).waitFor()
    assert(
      !(await p.evaluate((t) => JSON.stringify([localStorage, sessionStorage]).includes(t), token)),
    )
    assert.deepEqual(errors, [])
    console.log(
      'Review, defer, reject, lost response, replay, compare, exclusion and restore passed',
      width,
    )
    await context.close()
  }
} finally {
  await browser.close()
}
