// /api/health once per session: data counts and whether photo/voice reading is on.
import { useEffect, useState } from 'react'
import { api } from './api.js'

let pending = null
let cached = null

export function loadHealth() {
  if (cached) return Promise.resolve(cached)
  pending ??= api
    .health()
    .then((h) => (cached = h))
    .catch(() => {
      pending = null
      return null
    })
  return pending
}

export function useHealth() {
  const [h, setH] = useState(cached)
  useEffect(() => {
    if (!cached) loadHealth().then(setH)
  }, [])
  return h
}
