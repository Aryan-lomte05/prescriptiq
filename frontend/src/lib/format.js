// Number and money formatting in the Indian system (lakh grouping).

const rupee2 = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2, maximumFractionDigits: 2 })
const rupee0 = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const count = new Intl.NumberFormat('en-IN')

/** ₹2.28 for small unit prices, ₹1,250 for totals. */
export const inr = (n, exact = false) =>
  n == null || Number.isNaN(n) ? '—' : (exact || Math.abs(n) < 100 ? rupee2 : rupee0).format(n)

export const inrWhole = (n) => (n == null ? '—' : rupee0.format(Math.round(n)))
export const num = (n) => (n == null ? '—' : count.format(n))

export function date(iso, lang = 'en') {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString(lang === 'hi' ? 'hi-IN' : 'en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

/** Which word to use for one unit of this medicine: tablet, capsule, ml, g. */
export function unitWord(unit, name = '') {
  if (unit === 'ml' || unit === 'g') return unit
  return /capsule|cap\b/i.test(name) ? 'capsule' : 'tablet'
}
