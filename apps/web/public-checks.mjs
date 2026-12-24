import assert from 'node:assert/strict'
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from 'node:test'
import { build } from 'vite'

const run = '20260101T000000Z-12345678'
const names = ['index.html', 'measurements.csv', 'evidence.json']

function fixture(t) {
  const dir = join(import.meta.dirname, '../../artifacts/s10')
  mkdirSync(dir, { recursive: true })
  const root = mkdtempSync(join(dir, 'public-test-'))
  t.after(() => rmSync(root, { recursive: true, force: true }))
  function add(name, text = 'fixture') {
    const path = join(root, name)
    mkdirSync(join(path, '..'), { recursive: true })
    writeFileSync(path, text)
  }
  add('index.html', '<title>Test</title>')
  add('public/Schibsted-Grotesk-LICENSE.txt')
  return {
    root,
    add,
    compile: () =>
      build({
        root,
        configFile: join(import.meta.dirname, 'vite.config.js'),
        logLevel: 'silent',
      }),
  }
}

test('a local model cannot be copied into the dashboard', async (t) => {
  const { root, add, compile } = fixture(t)
  add('public/backup/model.pt')
  await assert.rejects(compile, /Unapproved public file/)
  assert(!existsSync(join(root, 'dist/backup/model.pt')))
})

test('the classroom build and the current three report files are accepted', async (t) => {
  const { root, add, compile } = fixture(t)
  await compile()
  assert(existsSync(join(root, 'dist/Schibsted-Grotesk-LICENSE.txt')))
  add('public/evidence/' + run + '/index.html')
  await assert.rejects(compile, /Unapproved public file/)
  add('src/evidence.local.json', JSON.stringify({ id: run }))
  await assert.rejects(compile, /Missing public file/)
  for (const name of names) add('public/evidence/' + run + '/' + name)
  await compile()
  for (const name of names) assert(existsSync(join(root, 'dist/evidence', run, name)))
  add('public/evidence/' + run + '/labels.json')
  await assert.rejects(compile, /Unapproved public file/)
})
