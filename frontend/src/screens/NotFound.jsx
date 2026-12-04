import { Link } from 'react-router-dom'
import { useLang } from '../lib/i18n.jsx'

export default function NotFound() {
  const { t } = useLang()
  return (
    <div className="wrap narrow page-head">
      <h1>{t('notFound.title')}</h1>
      <p>
        <Link to="/" viewTransition>
          {t('notFound.home')}
        </Link>
      </p>
    </div>
  )
}
