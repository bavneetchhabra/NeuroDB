import { existsSync, lstatSync, readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'

// Vite normally copies all public files, including files ignored by Git.
function checkPublicFiles({ root, publicDir }) {
  const license = 'Schibsted-Grotesk-LICENSE.txt'
  const expected = new Set([license])
  const summary = join(root, 'src', 'evidence.local.json')
  if (existsSync(summary)) {
    const { id } = JSON.parse(readFileSync(summary, 'utf8'))
    if (typeof id !== 'string' || !/^\d{8}T\d{6}Z-[a-f0-9]{8}$/.test(id))
      throw new Error('Invalid evidence run ID')
    for (const file of ['index.html', 'measurements.csv', 'evidence.json'])
      expected.add(join('evidence', id, file))
  }
  if (!publicDir || !lstatSync(publicDir).isDirectory()) throw new Error('Invalid public directory')
  for (const entry of readdirSync(publicDir, { recursive: true, withFileTypes: true })) {
    if (entry.isDirectory()) continue
    const name = relative(publicDir, join(entry.parentPath, entry.name))
    if (!entry.isFile() || !expected.delete(name)) throw new Error('Unapproved public file ' + name)
  }
  if (expected.size) throw new Error('Missing public file ' + [...expected].join(', '))
}

export default {
  plugins: [{ name: 'check-public-files', configResolved: checkPublicFiles }],
  server: { host: '127.0.0.1', proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { emptyOutDir: true },
}
