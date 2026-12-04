import { useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Camera, Keyboard, Mic } from 'lucide-react'
import Strip from '../components/Strip.jsx'
import RecentChecks from '../components/RecentChecks.jsx'
import { useLang } from '../lib/i18n.jsx'
import { useHealth } from '../lib/health.js'
import { handOff } from '../lib/handoff.js'
import { num } from '../lib/format.js'
import { screens } from '../screens/load.js'
import '../styles/home.css'

export default function Home() {
  const { t } = useLang()
  const health = useHealth()
  const navigate = useNavigate()
  const reading = health?.ocr_configured !== false

  // The next screen is almost certainly Check — fetch it while the visitor reads.
  useEffect(() => {
    const id = setTimeout(screens.check, 1200)
    return () => clearTimeout(id)
  }, [])

  const onPhoto = (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    handOff.photo = file
    navigate('/check?mode=photo', { viewTransition: true })
  }

  return (
    <>
      <section className="hero wrap">
        <div className="hero-text">
          <h1>{t('home.title')}</h1>
          <p className="lede">{t('home.lede')}</p>
          <div className="hero-actions">
            {reading && (
              <label className="btn primary">
                <Camera aria-hidden="true" />
                {t('home.photo')}
                <input type="file" accept="image/*" capture="environment" onChange={onPhoto} className="visually-hidden" />
              </label>
            )}
            {reading && (
              <Link className="btn" to="/check?mode=voice" viewTransition>
                <Mic aria-hidden="true" />
                {t('home.voice')}
              </Link>
            )}
            <Link className="btn" to="/check?mode=type" viewTransition>
              <Keyboard aria-hidden="true" />
              {t('home.type')}
            </Link>
          </div>
          <p className="trust">{t('home.trust')}</p>
        </div>
        <Strip />
      </section>

      <RecentChecks />

      <section className="steps wrap" aria-labelledby="how">
        <h2 id="how">{t('how.title')}</h2>
        <ol>
          <li>
            <h3>{t('how.read.t')}</h3>
            <p>{t('how.read.d')}</p>
          </li>
          <li>
            <h3>{t('how.match.t')}</h3>
            <p>{health?.brands ? t('how.match.d', { brands: num(+health.brands) }) : t('how.match.d0')}</p>
          </li>
          <li>
            <h3>{t('how.compare.t')}</h3>
            <p>{t('how.compare.d')}</p>
          </li>
        </ol>
      </section>

      <section className="limits wrap">
        <hr className="perf" />
        <div>
          <h2>{t('limits.title')}</h2>
          <p>{t('limits.body')}</p>
        </div>
      </section>
    </>
  )
}

