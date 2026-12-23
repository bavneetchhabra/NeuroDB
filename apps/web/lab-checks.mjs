import assert from 'node:assert/strict'
import { readFileSync, mkdirSync } from 'node:fs'
import { chromium } from 'playwright'
import { AxeBuilder } from '@axe-core/playwright'
const token = readFileSync('.env', 'utf8').match(/^OPERATOR_TOKEN=(.*)$/m)[1]
const dir = 'artifacts/s06/'
mkdirSync(dir, { recursive: true })
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'chrome' })
try {
  for (const [width, height] of [
    [1440, 900],
    [768, 1024],
    [390, 844],
  ]) {
    const context = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' })
    const page = await context.newPage()
    page.setDefaultTimeout(15000)
    await page.goto('http://127.0.0.1:8000')
    await page.locator('.actions .glass').click()
    await page.locator('.results').first().waitFor()
    const select = page.locator('.fixture select')
    const value = await select
      .locator('option')
      .filter({ hasText: 'Synthetic ·' })
      .first()
      .getAttribute('value')
    await select.selectOption(value)
    await page.locator('.results').first().waitFor()
    if (await page.locator('.mobile select').isVisible())
      await page.locator('.mobile select').selectOption('lab')
    else await page.getByRole('button', { name: 'QueryMind' }).click()
    const input = page.getByLabel('Operator token')
    await input.fill(token)
    await input.press('Enter')
    await page.locator('.labResults').waitFor()
    assert.match(await page.locator('.labResults').innerText(), /Result rows match/)
    await input.fill('')
    await page.locator('.labResults').evaluate((el) => el.scrollIntoView({ block: 'center' }))
    await page.screenshot({ path: dir + 'lab-' + width + '.jpg', quality: 88 })
    await page.locator('.lab summary').first().click()
    await page.locator('.lab summary').last().click()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true)
    assert.deepEqual(
      (
        await new AxeBuilder({ page })
          .include('.lab')
          .withTags(['wcag2a', 'wcag2aa', 'wcag21aa'])
          .analyze()
      ).violations.map((v) => v.id),
      [],
    )
    await page.getByRole('button', { name: 'Back to report' }).click()
    await page.locator('.results').first().waitFor()
    await context.close()
    console.log(
      'QueryMind entered by keyboard, measured, inspected, WCAG checked and returned',
      width,
      height,
    )
  }
} finally {
  await browser.close()
}
