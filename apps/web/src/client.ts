const rupees = new Intl.NumberFormat('en-IN')
export function money(paise: number) {
  const remainder = paise % 100
  return (
    '₹' +
    rupees.format(Math.floor(paise / 100)) +
    (remainder ? '.' + String(remainder).padStart(2, '0') : '')
  )
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
  ) {
    super(message)
  }
}
export async function api<T>(
  path: string,
  signal: AbortSignal,
  body?: object,
  options?: { token?: string; headers?: (h: Headers) => void },
): Promise<T> {
  const response = await fetch('/api/v1/' + path, {
    signal,
    ...(body && {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(options?.token && { Authorization: 'Bearer ' + options.token }),
      },
      body: JSON.stringify(body),
    }),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    throw new ApiError(
      error?.message || 'The database is unavailable.',
      response.status,
      error?.code,
    )
  }
  options?.headers?.(response.headers)
  return response.json()
}

export function mappings(count?: string) {
  if (!count) return 'Too many mappings to list'
  if (count.length > 15) return 'About 10^' + (count.length - 1) + ' feasible mappings'
  return count + (count === '1' ? ' feasible mapping' : ' feasible mappings')
}
