// Everything the app remembers lives on this device only.
//   checks       IndexedDB  — past results, newest first
//   sensitivities localStorage — what the patient declared
import { createStore, del, get, set, update } from 'idb-keyval'

const db = createStore('prescriptiq', 'checks')
const INDEX = 'index' // [{id, createdAt, names, monthlySaving}]

export const newId = () =>
  (crypto.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`).slice(0, 18)

export async function saveCheck(check) {
  await set(check.id, check, db)
  const summary = {
    id: check.id,
    createdAt: check.createdAt,
    names: check.inputs.map((m) => m.name),
    monthlySaving: check.monthlySaving ?? null,
  }
  await update(INDEX, (list = []) => [summary, ...list.filter((c) => c.id !== check.id)], db)
}

export const getCheck = (id) => get(id, db)
export const listChecks = async () => (await get(INDEX, db)) || []

export async function deleteCheck(id) {
  await del(id, db)
  await update(INDEX, (list = []) => list.filter((c) => c.id !== id), db)
}

export async function deleteAllChecks() {
  for (const c of await listChecks()) await del(c.id, db)
  await del(INDEX, db)
}

const SENS = 'prescriptiq.sensitivities'

export function getSensitivities() {
  try {
    const v = JSON.parse(localStorage.getItem(SENS) || '[]')
    return Array.isArray(v) ? v.filter((s) => typeof s === 'string') : []
  } catch {
    return []
  }
}

export function setSensitivities(list) {
  localStorage.setItem(SENS, JSON.stringify(list))
}
