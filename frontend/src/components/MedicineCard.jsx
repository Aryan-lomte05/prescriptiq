// One medicine on the results screen. Every number shown is from the API;
// every question the patient is asked has a one-tap answer.
import { useState } from 'react'
import { AlertTriangle, Check as CheckIcon, Info, MapPin, ShieldAlert } from 'lucide-react'
import NameField from './NameField.jsx'
import { inr, inrWhole, unitWord } from '../lib/format.js'
import { useLang } from '../lib/i18n.jsx'
import { hasExactMatch } from '../lib/summary.js'

/** One note per declared sensitivity, listing every salt that overlaps with it. */
const groupAlerts = (alerts) =>
  alerts.reduce((acc, a) => ((acc[a.declared_sensitivity] ||= []).push(a.composition), acc), {})

const KENDRA_SEARCH = 'https://www.google.com/maps/search/Jan+Aushadhi+Kendra+near+me'

function Composition({ items }) {
  const { t } = useLang()
  if (!items.length) return null
  return (
    <div className="comp">
      <span className="comp-label">{t('med.composition')}</span>
      <ul>
        {items.map((c) => (
          <li key={c.salt}>
            {c.salt}
            {c.strength && <b>{c.strength}</b>}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Choices({ r, act, legend, withMatch = true }) {
  const res = r.resolution
  const primary = [
    { id: res.brand_id, name: res.matched_name, manufacturer: res.manufacturer,
      composition: r.composition.map((c) => `${c.salt} ${c.strength}`.trim()).join(' + '),
      mrp: r.brand_mrp, pack: r.brand_pack },
  ]
  const options = [...(withMatch ? primary : []), ...res.alternatives]
  const { t } = useLang()
  return (
    <fieldset className="choices">
      <legend>{legend}</legend>
      {options.map((o) => (
        <button key={o.id} type="button" className="choice" onClick={() => act.pick(o.id)}>
          <span className="c-name">{o.name}</span>
          <span className="c-comp">{o.composition}</span>
          {o.mrp != null && <span className="c-price">{t('price.mrpPack', { mrp: inr(o.mrp, true), pack: o.pack })}</span>}
        </button>
      ))}
    </fieldset>
  )
}

function Confirm({ r, input, act }) {
  const { t } = useLang()
  const res = r.resolution
  const [name, setName] = useState(input.name)
  const [strength, setStrength] = useState(input.strength || '')

  if (res.kind === 'unmatched') {
    return (
      <div className="ask">
        <p className="note check">
          <AlertTriangle aria-hidden="true" />
          <span>
            <strong>{t('med.notFound.t')}</strong> {t('med.notFound.d')}
          </span>
        </p>
        <form className="ask-fix" onSubmit={(e) => {
          e.preventDefault()
          if (name.trim()) act.rename(name.trim())
        }}>
          <NameField value={name} onChange={setName} onPick={(it) => act.pin(it.name, it.id)}
            label={t('review.name')} placeholder={t('review.namePlaceholder')} />
          <button className="btn primary small" type="submit">{t('med.fix')}</button>
        </form>
      </div>
    )
  }
  if (res.needs_confirmation && res.confirm_reason === 'several_versions')
    return <Choices r={r} act={act} legend={t('med.several', { name: r.input_name })} />
  if (res.needs_confirmation && res.confirm_reason === 'strength_missing') {
    return (
      <form className="ask ask-fix" onSubmit={(e) => {
        e.preventDefault()
        if (strength.trim()) act.strength(strength.trim())
      }}>
        <div className="field">
          <label htmlFor={`st-${r.input_name}`}>{t('med.strengthMissing')}</label>
          <input id={`st-${r.input_name}`} className="input" value={strength} placeholder={t('review.strengthPlaceholder')}
            onChange={(e) => setStrength(e.target.value)} />
        </div>
        <button className="btn primary small" type="submit">{t('med.fix')}</button>
      </form>
    )
  }
  if (res.needs_confirmation && (res.confirm_reason === 'typo' || res.confirm_reason === 'closest')) {
    return (
      <div className="ask">
        <p className="note check">
          <Info aria-hidden="true" />
          <span>{t(res.confirm_reason === 'typo' ? 'med.typo' : 'med.closest', { name: res.matched_name })}</span>
        </p>
        <div className="row-actions">
          <button type="button" className="btn small primary" onClick={() => act.pick(res.brand_id)}>
            <CheckIcon aria-hidden="true" />
            {t('med.confirmYes')}
          </button>
        </div>
        {res.alternatives.length > 0 && <Choices r={r} act={act} withMatch={false} legend={t('med.orOneOf')} />}
      </div>
    )
  }
  if (res.composition_status === 'check' && !input.more_listed) {
    return (
      <div className="ask">
        <p className="note check">
          <Info aria-hidden="true" />
          <span>{t('med.stripCheck', { salts: r.composition.map((c) => c.salt).join(', ') })}</span>
        </p>
        <div className="row-actions">
          <button type="button" className="btn small primary" onClick={act.confirmComposition}>
            <CheckIcon aria-hidden="true" />
            {t('med.stripYes')}
          </button>
          <button type="button" className="btn small" onClick={act.moreListed}>
            {t('med.stripMore')}
          </button>
        </div>
      </div>
    )
  }
  return null
}

function PriceBars({ pc, unit }) {
  const { t } = useLang()
  const max = Math.max(pc.brand_per_unit, pc.generic_per_unit) || 1
  const pct = Math.abs(pc.saving_percent)
  return (
    <div className="bars" role="group" aria-label={t('price.per', { unit })}>
      <div className="bar-row">
        <span className="bar-label">{t('price.brand')}</span>
        <span className="bar" style={{ '--w': pc.brand_per_unit / max }} />
        <span className="bar-val">
          {inr(pc.brand_per_unit, true)} <small>{t('price.per', { unit })}</small>
        </span>
      </div>
      <div className="bar-row ja">
        <span className="bar-label">{t('price.ja')}</span>
        <span className="bar" style={{ '--w': pc.generic_per_unit / max }} />
        <span className="bar-val">
          {inr(pc.generic_per_unit, true)} <small>{t('price.per', { unit })}</small>
        </span>
      </div>
      <p className={`delta ${pc.saving_percent > 0 ? 'less' : pc.saving_percent < 0 ? 'more' : ''}`}>
        {pc.saving_percent > 0 ? t('price.less', { pct }) : pc.saving_percent < 0 ? t('price.more', { pct }) : t('price.same')}
      </p>
    </div>
  )
}

function JanAushadhi({ r, input }) {
  const { t } = useLang()
  const ja = r.jan_aushadhi
  if (input.more_listed) return <p className="note plain"><Info aria-hidden="true" /><span>{t('med.moreListed')}</span></p>
  if (r.resolution.kind === 'unmatched') return null
  if (r.resolution.composition_status === 'truncated')
    return <p className="note plain"><Info aria-hidden="true" /><span>{t('med.truncated')}</span></p>
  if (ja.match_status === 'none') return <p className="ja-none">{t('ja.none')}</p>
  if (ja.match_status === 'different_strength')
    return <p className="note plain"><Info aria-hidden="true" /><span>{t('ja.different', { list: ja.other_strengths.join('; ') })}</span></p>
  if (ja.match_status !== 'exact' && ja.match_status !== 'needs_strip_check') return null

  return (
    <div className="ja-block">
      <p className="ja-kicker">
        <CheckIcon aria-hidden="true" />
        {t(ja.match_status === 'exact' ? 'ja.exact' : 'ja.needsCheck')}
      </p>
      <p className="ja-name">{ja.name}</p>
      <p className="tiny muted">
        {ja.price_pending ? t('price.pending') : t('price.mrpPack', { mrp: inr(ja.mrp, true), pack: ja.pack })}
        {' · '}
        {t('ja.code', { code: ja.code })}
      </p>
      {hasExactMatch(r, input) && (
        <a className="kendra" href={KENDRA_SEARCH} target="_blank" rel="noopener noreferrer">
          <MapPin aria-hidden="true" />
          {t('ja.find')}
        </a>
      )}
    </div>
  )
}

function Cost({ r }) {
  const { t } = useLang()
  const cp = r.cost_projection
  const rows = [
    cp.course && { key: 'course', label: t('cost.course', { days: cp.course_days }), p: cp.course },
    { key: 'month', label: t('cost.month'), p: cp.monthly },
  ].filter(Boolean)
  return (
    <table className="cost">
      <caption>{t('cost.title', { n: cp.doses_per_day })}</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">{t('cost.brand')}</th>
          <th scope="col">{t('cost.ja')}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ key, label, p }) => (
          <tr key={key}>
            <th scope="row">{label}</th>
            <td>{inrWhole(p.branded)}</td>
            <td className="ja">{inrWhole(p.generic)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function SameComposition({ sc, name }) {
  const { t } = useLang()
  const unit = unitWord(sc.unit, name)
  return (
    <details className="same">
      <summary>{t('same.title', { n: sc.count })}</summary>
      <p className="small muted">
        {t('same.range', {
          min: inr(sc.min_per_unit, true), max: inr(sc.max_per_unit, true),
          median: inr(sc.median_per_unit, true), per: t('price.per', { unit }),
        })}
      </p>
      <p className="tiny same-h">{t('same.lowest')}</p>
      <ul>
        {sc.cheapest.map((b) => (
          <li key={b.name}>
            <span>
              {b.name}
              {b.manufacturer && <small> · {b.manufacturer}</small>}
            </span>
            <b>{inr(b.price_per_unit, true)}</b>
          </li>
        ))}
      </ul>
    </details>
  )
}

export default function MedicineCard({ r, input, act, busy }) {
  const { t } = useLang()
  const res = r.resolution
  const title = res.matched_name || r.input_name
  const unit = unitWord(r.price_unit, title)
  const exact = hasExactMatch(r, input)
  const showPrices = exact && r.price_comparison
  const attention = (res.needs_confirmation && !input.more_listed) || res.kind === 'unmatched'

  return (
    <article className="med sheet" data-attention={attention || undefined} aria-busy={busy || undefined}>
      <header className="med-head">
        {res.matched_name && !res.matched_name.toLowerCase().startsWith(r.input_name.toLowerCase()) && (
          <p className="tiny muted">{t('med.writtenAs', { name: r.input_name })}</p>
        )}
        <h3>{title}</h3>
        {res.manufacturer && <p className="small muted">{t('med.by', { maker: res.manufacturer })}</p>}
      </header>

      <Composition items={r.composition} />
      <Confirm r={r} input={input} act={act} />

      {Object.entries(groupAlerts(r.allergy_alerts)).map(([declared, salts]) => (
        <p key={declared} className="note overlap">
          <ShieldAlert aria-hidden="true" />
          <span>{t('allergy.text', { salt: salts.join(', '), declared })}</span>
        </p>
      ))}

      {res.kind !== 'unmatched' && (
        <>
          <hr className="perf" />
          {showPrices && <PriceBars pc={r.price_comparison} unit={unit} />}
          {!showPrices && r.brand_price_per_unit != null && (
            <p className="solo-price">
              <b>{inr(r.brand_price_per_unit, true)}</b> {t('price.per', { unit })}
            </p>
          )}
          {r.brand_mrp != null && r.brand_pack && (
            <p className="tiny muted">{t('price.mrpPack', { mrp: inr(r.brand_mrp, true), pack: r.brand_pack })}</p>
          )}
          <JanAushadhi r={r} input={input} />
          {showPrices && r.cost_projection && <Cost r={r} />}
          {showPrices && !r.cost_projection && r.price_comparison.unit === 'unit' && !input.frequency && (
            <p className="tiny muted">{t('cost.addDose')}</p>
          )}
          {r.same_composition && !input.more_listed && <SameComposition sc={r.same_composition} name={title} />}
        </>
      )}
    </article>
  )
}
