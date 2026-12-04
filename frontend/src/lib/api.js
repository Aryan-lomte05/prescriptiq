// All network calls. Same-origin `/api` in production (Vercel rewrites it to the
// Python function); Vite proxies it to localhost:8000 in development.
const BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(code, status = 0, message = '') {
    super(message || code)
    this.code = code
    this.status = status
  }
}

async function request(path, { body, timeout = 30000, method } = {}, retried = false) {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeout)
  let res
  try {
    res = await fetch(BASE + path, {
      method: method || (body ? 'POST' : 'GET'),
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
    })
  } catch (e) {
    throw new ApiError(e.name === 'AbortError' ? 'TIMEOUT' : navigator.onLine ? 'NETWORK' : 'OFFLINE')
  } finally {
    clearTimeout(timer)
  }
  const data = await res.json().catch(() => null)
  if (res.ok) return data
  const code = data?.code || (res.status === 429 ? 'RATE_LIMITED' : res.status >= 500 ? 'SERVER' : 'HTTP_ERROR')
  // A cold serverless start answers WARMING_UP once; the data is ready a moment later.
  if (code === 'WARMING_UP' && !retried) {
    await new Promise((r) => setTimeout(r, 2500))
    return request(path, { body, timeout, method }, true)
  }
  throw new ApiError(code, res.status, data?.message)
}

export const api = {
  health: () => request('/api/health', { timeout: 15000 }),
  ocr: (imageBase64) => request('/api/ocr', { body: { image_base64: imageBase64 }, timeout: 60000 }),
  voice: (audioBase64, filename, language = 'auto') =>
    request('/api/voice/prescribe', {
      body: { audio_base64: audioBase64, filename, language },
      timeout: 60000,
    }),
  resolve: (medicines, allergyProfile = []) =>
    request('/api/resolve', { body: { medicines, allergy_profile: allergyProfile } }),
  search: (q, signal) =>
    fetch(`${BASE}/api/resolve/search?q=${encodeURIComponent(q)}`, { signal })
      .then((r) => (r.ok ? r.json() : { results: [] }))
      .then((d) => d.results || []),
}
