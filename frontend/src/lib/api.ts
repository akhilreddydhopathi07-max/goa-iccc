const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') || ''

export function token() {
  return localStorage.getItem('gfs_token')
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function handle(r: Response) {
  if (r.status === 401) {
    localStorage.removeItem('gfs_token')
    if (!location.pathname.startsWith('/login')) location.href = '/login'
  }
  if (!r.ok) {
    let msg = r.statusText
    try {
      const j = await r.json()
      msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail)
    } catch { /* ignore */ }
    throw new ApiError(r.status, msg)
  }
  const ct = r.headers.get('content-type') || ''
  return ct.includes('json') ? r.json() : r.blob()
}

function headers(json = true): HeadersInit {
  const h: Record<string, string> = {}
  const t = token()
  if (t) h.Authorization = `Bearer ${t}`
  if (json) h['Content-Type'] = 'application/json'
  return h
}

export const api = {
  get: <T = any>(p: string): Promise<T> => fetch(BASE + '/api' + p, { headers: headers(false) }).then(handle),
  post: <T = any>(p: string, body?: unknown): Promise<T> =>
    fetch(BASE + '/api' + p, { method: 'POST', headers: headers(), body: body === undefined ? undefined : JSON.stringify(body) }).then(handle),
  patch: <T = any>(p: string, body: unknown): Promise<T> =>
    fetch(BASE + '/api' + p, { method: 'PATCH', headers: headers(), body: JSON.stringify(body) }).then(handle),
  upload: <T = any>(p: string, form: FormData): Promise<T> =>
    fetch(BASE + '/api' + p, { method: 'POST', headers: headers(false), body: form }).then(handle),
  blobUrl: async (p: string) => URL.createObjectURL((await fetch(BASE + '/api' + p, { headers: headers(false) }).then(handle)) as Blob),
}
