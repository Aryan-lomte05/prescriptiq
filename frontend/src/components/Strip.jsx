// The hero: a blister strip in CSS 3D. It turns over once on load to show the
// printed back — composition and price — filled with live numbers from the API.
// Pointer tilt is a cheap transform on one element; no WebGL, no library.
import { useEffect, useRef, useState } from 'react'
import { RotateCcw } from 'lucide-react'
import { api } from '../lib/api.js'
import { inr } from '../lib/format.js'
import { useLang } from '../lib/i18n.jsx'

const EXAMPLE = 'Dolo 650'
const POCKETS = Array.from({ length: 10 }, (_, i) => i)

function useExample() {
  const [ex, setEx] = useState(null)
  useEffect(() => {
    let live = true
    const run = () =>
      api
        .resolve([{ name: EXAMPLE }])
        .then((d) => {
          const r = d.results[0]
          if (live && r.price_comparison) setEx(r)
        })
        .catch(() => {})
    // Don't compete with first paint.
    const id = 'requestIdleCallback' in window ? requestIdleCallback(run, { timeout: 1500 }) : setTimeout(run, 300)
    return () => {
      live = false
      if ('cancelIdleCallback' in window) cancelIdleCallback(id)
      else clearTimeout(id)
    }
  }, [])
  return ex
}

export default function Strip() {
  const { t } = useLang()
  const ex = useExample()
  const [back, setBack] = useState(false)
  const stage = useRef(null)

  // Turn over once, shortly after the data arrives (or immediately with reduced motion).
  useEffect(() => {
    if (!ex) return
    const id = setTimeout(() => setBack(true), 650)
    return () => clearTimeout(id)
  }, [ex])

  useEffect(() => {
    const el = stage.current
    if (!el || window.matchMedia('(pointer: coarse), (prefers-reduced-motion: reduce)').matches) return
    let frame = 0
    const onMove = (e) => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const r = el.getBoundingClientRect()
        const x = (e.clientX - r.left) / r.width - 0.5
        const y = (e.clientY - r.top) / r.height - 0.5
        el.style.setProperty('--tx', `${(-y * 10).toFixed(2)}deg`)
        el.style.setProperty('--ty', `${(x * 14).toFixed(2)}deg`)
        el.style.setProperty('--gx', `${((x + 0.5) * 100).toFixed(1)}%`)
      })
    }
    const onLeave = () => {
      el.style.setProperty('--tx', '0deg')
      el.style.setProperty('--ty', '0deg')
    }
    el.addEventListener('pointermove', onMove, { passive: true })
    el.addEventListener('pointerleave', onLeave)
    return () => {
      cancelAnimationFrame(frame)
      el.removeEventListener('pointermove', onMove)
      el.removeEventListener('pointerleave', onLeave)
    }
  }, [])

  const pc = ex?.price_comparison
  const comp = ex?.composition.map((c) => `${c.salt} ${c.strength}`.trim()).join(' + ')

  return (
    <figure className="stage" ref={stage}>
      <div className="tilt">
      <div className="strip" data-back={back}>
        <div className="face front" aria-hidden={back}>
          <div className="pockets">
            {POCKETS.map((i) => (
              <span key={i} className="pocket">
                <span className="pill" />
              </span>
            ))}
          </div>
        </div>

        <div className="face back" aria-hidden={!back}>
          <div className="print" aria-hidden="true">
            {POCKETS.slice(0, 6).map((i) => (
              <span key={i}>{ex?.resolution.matched_name || ''}</span>
            ))}
          </div>
          {ex ? (
            <div className="label">
              <p className="label-name">{ex.resolution.matched_name}</p>
              <p className="label-comp">
                <span>{t('strip.composition')}</span> {comp}
              </p>
              <dl className="label-prices">
                <div>
                  <dt>{t('strip.brand')}</dt>
                  <dd>
                    {inr(pc.brand_per_unit)} <small>{t('strip.perUnit')}</small>
                  </dd>
                </div>
                <div className="ja">
                  <dt>{t('strip.ja')}</dt>
                  <dd>
                    {inr(pc.generic_per_unit)} <small>{t('strip.perUnit')}</small>
                  </dd>
                </div>
              </dl>
              {pc.saving_percent > 0 && <p className="label-less">{t('strip.less', { pct: pc.saving_percent })}</p>}
            </div>
          ) : (
            <div className="label skeleton" aria-hidden="true">
              <i />
              <i />
              <i />
            </div>
          )}
        </div>
      </div>
      </div>

      <figcaption>
        <span>{ex ? t('strip.caption') : ' '}</span>
        {ex && (
          <button type="button" className="btn ghost small" onClick={() => setBack((b) => !b)}>
            <RotateCcw aria-hidden="true" />
            {t('strip.flip')}
          </button>
        )}
      </figcaption>
    </figure>
  )
}
