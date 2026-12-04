import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronRight } from 'lucide-react'
import { listChecks } from '../lib/store.js'
import { date, inrWhole } from '../lib/format.js'
import { useLang } from '../lib/i18n.jsx'

/** A list of saved checks. `limit` shows the newest few with a link to all. */
export function CheckList({ checks, onDelete }) {
  const { t, lang } = useLang()
  return (
    <ul className="checks">
      {checks.map((c) => (
        <li key={c.id}>
          <Link to={`/c/${c.id}`} viewTransition className="check-row">
            <span className="check-date">{date(c.createdAt, lang)}</span>
            <span className="check-names">{c.names.join(', ')}</span>
            {c.monthlySaving > 0 && (
              <span className="check-saving">{t('history.saving', { amount: inrWhole(c.monthlySaving) })}</span>
            )}
            <ChevronRight aria-hidden="true" className="check-go" />
          </Link>
          {onDelete && (
            <button type="button" className="btn ghost small" onClick={() => onDelete(c.id)}>
              {t('history.delete')}
            </button>
          )}
        </li>
      ))}
    </ul>
  )
}

export default function RecentChecks() {
  const { t } = useLang()
  const [checks, setChecks] = useState([])
  useEffect(() => {
    listChecks().then(setChecks).catch(() => {})
  }, [])
  if (!checks.length) return null
  return (
    <section className="recent wrap" aria-labelledby="recent">
      <h2 id="recent">{t('home.recent')}</h2>
      <CheckList checks={checks.slice(0, 3)} />
      {checks.length > 3 && (
        <Link to="/history" viewTransition className="small">
          {t('home.allChecks')}
        </Link>
      )}
    </section>
  )
}
