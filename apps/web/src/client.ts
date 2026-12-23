const rupees = new Intl.NumberFormat('en-IN')
export function money(paise: number) {
  const remainder = paise % 100
  return (
    '₹' +
    rupees.format(Math.floor(paise / 100)) +
    (remainder ? '.' + String(remainder).padStart(2, '0') : '')
  )
}

export async function api<T>(path: string, signal: AbortSignal, body?: object): Promise<T> {
  const response = await fetch('/api/v1/' + path, {
    signal,
    ...(body && {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new Error(error?.message || 'The database is unavailable.')
  }
  return response.json()
}
