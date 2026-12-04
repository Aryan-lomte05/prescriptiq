import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AlertTriangle, ExternalLink, Plus, Printer, Share2 } from 'lucide-react'
import MedicineCard from '../components/MedicineCard.jsx'
import { api } from '../lib/api.js'
import { date, inr, inrWhole, num } from '../lib/format.js'
import { errorText, useLang } from '../lib/i18n.jsx'
import { getCheck, getSensitivities, saveCheck } from '../lib/store.js'
import { shareText, summarize, toRequest } from '../lib/summary.js'
import '../styles/result.css'

/** Counts up to the saving once — the one orchestrated moment on this screen. */
function CountUp({ value, format }) {
  const [shown, setShown] = useState(() =>
    window.matchMedia('(prefers-reduced-motion: reduce)').matches ? value : 0,
  )
  const from = useRef(shown)
  useEffect(() => {
    if (from.current === value) return
    const start = performance.now()
    const a = from.current
    let id
    const step = (now) => {
      const k = Math.min(1, (now - start) / 900)
      const eased = 1 - Math.pow(1 - k, 4)
      setShown(a + (value - a) * eased)
      if (k < 1) id = requestAnimationFrame(step)
      else from.current = value
    }
    id = requestAnimationFrame(step)
    return () => cancelAnimationFrame(id)
  }, [value])
  return <>{format(shown)}</>
}

function Summary({ check }) {
  const { t, lang } = useLang()
  const s = useMemo(() => summarize(check.response, check.inputs), [check])
  return (
    <header className="summary">
      <p className="small muted">{t('results.checked', { date: date(check.createdAt, lang) })}</p>
      <h1>{t('results.title')}</h1>
      {s.monthlySaving > 0 ? (
        <p className="headline">
          {/* Translate with a marker where the amount goes, then put the animated amount there. */}
          {t('results.summarySaving', { n: s.withSaving, amount: '\u0000' })
            .split('\u0000')
            .flatMap((part, i) => (i ? [<b key="amt" className="amount"><CountUp value={s.monthlySaving} format={inrWhole} /></b>, part] : [part]))}
        </p>
      ) : (
        <p className="headline">
          {s.matches
            ? t('results.summaryMatches', { n: s.matches, total: s.total })
            : s.pending
              ? t('results.summaryPending')
              : t('results.summaryNone')}
        </p>
      )}
      {s.attention > 0 && (
        <p className="note check">
          <AlertTriangle aria-hidden="true" />
          <span>{t('results.needsYou', { n: s.attention })}</span>
        </p>
      )}
    </header>
  )
}

function Interactions({ data }) {
  const { t } = useLang()
  if (!data || data.checked_pairs === 0) return null
  return (
    <section className="inter" aria-labelledby="inter">
      <h2 id="inter">{t('inter.title')}</h2>
      {data.found.length ? (
        <>
          <ul>
            {data.found.map((f) => (
              <li key={f.salt_a + f.salt_b} className="note check">
                <AlertTriangle aria-hidden="true" />
                <span>
                  <strong>
                    {f.salt_a} + {f.salt_b}
                  </strong>{' '}
                  {f.description} <small className="muted">({f.source})</small>
                </span>
              </li>
            ))}
          </ul>
          <p className="tiny muted">{t('inter.note')}</p>
        </>
      ) : (
        <p className="muted small">{t('inter.none', { n: data.checked_pairs })}</p>
      )}
    </section>
  )
}

function Sources({ sources }) {
  const { t, lang } = useLang()
  return (
    <section className="sources" aria-labelledby="sources">
      <h2 id="sources">{t('sources.title')}</h2>
      <ul>
        {sources.map((s) => (
          <li key={s.name}>
            {s.url ? (
              <a href={s.url} target="_blank" rel="noopener noreferrer">
                {s.name}
                <ExternalLink aria-hidden="true" />
              </a>
            ) : (
              s.name
            )}
            <span className="tiny muted">
              {t(s.id === 'brands' ? 'sources.brands' : 'sources.ja', { n: num(s.count), date: date(s.fetched, lang) })}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function Result() {
  const { id } = useParams()
  const { t } = useLang()
  const [check, setCheck] = useState(undefined)
  const [busyIndex, setBusyIndex] = useState(null)
  const [error, setError] = useState(null)
  const [toast, setToast] = useState('')

  useEffect(() => {
    let live = true
    getCheck(id)
      .then((c) => live && setCheck(c || null))
      .catch(() => live && setCheck(null))
    return () => {
      live = false
    }
  }, [id])

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), 2200)
    return () => clearTimeout(timer)
  }, [toast])

  /** Apply the patient's answer to medicine i, then look everything up again. */
  const answer = useCallback(
    async (i, patch, { lookup = true } = {}) => {
      const inputs = check.inputs.map((m, j) => (j === i ? { ...m, ...patch } : m))
      let next = { ...check, inputs }
      setError(null)
      if (lookup) {
        setBusyIndex(i)
        try {
          const response = await api.resolve(inputs.map(toRequest), getSensitivities())
          next = { ...next, response }
        } catch (e) {
          setError(e)
          setBusyIndex(null)
          return
        }
        setBusyIndex(null)
      }
      next.monthlySaving = summarize(next.response, next.inputs).monthlySaving
      setCheck(next)
      saveCheck(next)
    },
    [check],
  )

  const actionsFor = (i, r) => ({
    pick: (brandId) => answer(i, { brand_id: brandId, composition_confirmed: false }),
    pin: (name, brandId) => answer(i, { name, brand_id: brandId, strength: null }),
    rename: (name) => answer(i, { name, brand_id: null }),
    strength: (strength) => answer(i, { strength, brand_id: null }),
    confirmComposition: () => answer(i, { brand_id: r.resolution.brand_id, composition_confirmed: true }),
    moreListed: () => answer(i, { more_listed: true }, { lookup: false }),
  })

  const share = async () => {
    const text = shareText(check.response, check.inputs, t, (n) => inr(n, true))
    try {
      if (navigator.share) await navigator.share({ title: t('results.shareTitle'), text })
      else {
        await navigator.clipboard.writeText(text)
        setToast(t('results.copied'))
      }
    } catch {
      /* the share sheet was dismissed */
    }
  }

  if (check === undefined) return <div className="wrap narrow" aria-busy="true" />
  if (check === null)
    return (
      <div className="wrap narrow page-head">
        <h1>{t('history.missing')}</h1>
        <Link className="btn primary" to="/check" viewTransition>
          {t('history.start')}
        </Link>
      </div>
    )

  const { response, inputs } = check
  return (
    <div className="wrap narrow result">
      <Summary check={check} />

      {error && (
        <p className="note check" role="alert">
          <AlertTriangle aria-hidden="true" />
          <span>{errorText(t, error)}</span>
        </p>
      )}

      <div className="meds">
        {response.results.map((r, i) => (
          <MedicineCard key={`${i}-${inputs[i].name}`} r={r} input={inputs[i]} act={actionsFor(i, r)} busy={busyIndex === i} />
        ))}
      </div>

      <Interactions data={response.interactions} />

      <div className="result-actions no-print">
        <button type="button" className="btn" onClick={share}>
          <Share2 aria-hidden="true" />
          {t('results.share')}
        </button>
        <button type="button" className="btn" onClick={() => window.print()}>
          <Printer aria-hidden="true" />
          {t('results.print')}
        </button>
        <Link className="btn primary" to="/check" viewTransition>
          <Plus aria-hidden="true" />
          {t('results.new')}
        </Link>
      </div>

      <Sources sources={response.sources} />
      {busyIndex != null && (
        <p className="visually-hidden" role="status">
          {t('results.updating')}
        </p>
      )}
      {toast && (
        <p className="toast" role="status">
          {toast}
        </p>
      )}
    </div>
  )
}
