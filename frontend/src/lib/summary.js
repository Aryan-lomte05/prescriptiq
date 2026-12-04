// Derived facts about one check. Pure functions over the API response.

/** The fields the API accepts for one medicine. */
export function toRequest(m) {
  return {
    name: m.name.trim(),
    strength: m.strength?.trim() || null,
    form: m.form || null,
    frequency: m.frequency?.trim() || null,
    duration: m.duration?.trim() || null,
    brand_id: m.brand_id ?? null,
    composition_confirmed: !!m.composition_confirmed,
  }
}

/** A Jan Aushadhi match the patient can rely on: exact, and not contradicted by the strip. */
export const hasExactMatch = (r, input) => r.jan_aushadhi.match_status === 'exact' && !input?.more_listed

/** Does this medicine still need the patient to look at the strip? */
export function needsAttention(r, input) {
  if (input?.more_listed) return false
  return r.resolution.needs_confirmation || r.resolution.kind === 'unmatched'
}

export function summarize(response, inputs) {
  const results = response?.results || []
  let monthly = 0
  let withSaving = 0
  let matches = 0
  let attention = 0
  let pending = 0
  results.forEach((r, i) => {
    const input = inputs[i]
    if (needsAttention(r, input)) attention++
    if (r.jan_aushadhi.match_status === 'needs_strip_check' && !input?.more_listed) pending++
    if (!hasExactMatch(r, input)) return
    matches++
    const s = r.cost_projection?.monthly?.saving
    if (s > 0) {
      monthly += s
      withSaving++
    }
  })
  return { total: results.length, matches, pending, attention, monthlySaving: withSaving ? monthly : null, withSaving }
}

/** Plain-text version for sharing (WhatsApp, SMS, copy). */
export function shareText(response, inputs, t, fmt) {
  const lines = [t('results.shareTitle'), '']
  ;(response?.results || []).forEach((r, i) => {
    const name = r.resolution.matched_name || r.input_name
    const comp = r.composition.map((c) => `${c.salt} ${c.strength}`.trim()).join(' + ')
    lines.push(`• ${name}${comp ? ` — ${comp}` : ''}`)
    if (hasExactMatch(r, inputs[i]) && r.jan_aushadhi.name) {
      const pc = r.price_comparison
      lines.push(`  ${t('price.ja')}: ${r.jan_aushadhi.name}${pc ? ` (${fmt(pc.generic_per_unit)} vs ${fmt(pc.brand_per_unit)})` : ''}`)
    }
  })
  lines.push('', t('footer.mrp'), t('footer.notAdvice'), location.origin)
  return lines.join('\n')
}
