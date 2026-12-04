import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { Phone } from 'lucide-react'
import { useHealth } from '../lib/health.js'
import { date, num } from '../lib/format.js'
import { useLang } from '../lib/i18n.jsx'
import '../styles/pages.css'

const HELPLINE = '1800-180-8080'
const LINKS = {
  dataset: 'https://www.kaggle.com/datasets/shudhanshusingh/az-medicine-dataset-of-india',
  pmbjp: 'https://janaushadhi.gov.in',
}

export default function About() {
  const { t, lang } = useLang()
  const h = useHealth()
  const { hash } = useLocation()

  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [hash])

  return (
    <div className="wrap narrow page prose">
      <header className="page-head">
        <h1>{t('about.title')}</h1>
        <p>{t('about.lede')}</p>
      </header>

      <section id="data" aria-labelledby="a-data">
        <h2 id="a-data">{t('about.data')}</h2>
        <ul>
          <li>
            <a href={LINKS.dataset} target="_blank" rel="noopener noreferrer">
              {t('about.dataBrands', { n: h?.brands && num(+h.brands) })}
            </a>
          </li>
          <li>
            <a href={LINKS.pmbjp} target="_blank" rel="noopener noreferrer">
              {t('about.dataJa', {
                n: h?.jan_aushadhi_products && num(+h.jan_aushadhi_products),
                date: h?.jan_aushadhi_fetched_at && date(h.jan_aushadhi_fetched_at, lang),
              })}
            </a>
          </li>
          <li>{t('about.dataQuality')}</li>
        </ul>
      </section>

      <section aria-labelledby="a-match">
        <h2 id="a-match">{t('about.match')}</h2>
        <ul>
          <li>{t('about.match1')}</li>
          <li>{t('about.match2')}</li>
          <li>{t('about.match3')}</li>
        </ul>
      </section>

      <section aria-labelledby="a-limits">
        <h2 id="a-limits">{t('about.limits')}</h2>
        <ul>
          <li>{t('about.limit1')}</li>
          <li>{t('about.limit2')}</li>
          <li>{t('about.limit3')}</li>
        </ul>
      </section>

      <section id="privacy" aria-labelledby="a-privacy">
        <h2 id="a-privacy">{t('about.privacy')}</h2>
        <ul>
          <li>{t('about.privacy1')}</li>
          <li>{t('about.privacy2')}</li>
        </ul>
      </section>

      <hr className="perf" />
      <p className="helpline">
        <Phone aria-hidden="true" />
        <span>
          {t('about.help')}: <a href={`tel:${HELPLINE.replaceAll('-', '')}`}>{HELPLINE}</a>
        </span>
      </p>
      {h?.data_built_at && <p className="tiny muted">{t('about.version', { date: date(h.data_built_at, lang) })}</p>}
    </div>
  )
}
