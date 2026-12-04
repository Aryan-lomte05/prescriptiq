import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckList } from '../components/RecentChecks.jsx'
import { deleteAllChecks, deleteCheck, listChecks } from '../lib/store.js'
import { useLang } from '../lib/i18n.jsx'
import '../styles/home.css'
import '../styles/pages.css'

export default function History() {
  const { t } = useLang()
  const [checks, setChecks] = useState(null)

  useEffect(() => {
    listChecks().then(setChecks).catch(() => setChecks([]))
  }, [])

  const remove = async (id) => {
    await deleteCheck(id)
    setChecks((cs) => cs.filter((c) => c.id !== id))
  }

  const removeAll = async () => {
    if (!window.confirm(t('history.confirmAll'))) return
    await deleteAllChecks()
    setChecks([])
  }

  return (
    <div className="wrap narrow page">
      <header className="page-head">
        <h1>{t('history.title')}</h1>
        <p>{t('history.lede')}</p>
      </header>
      {checks === null ? null : checks.length ? (
        <>
          <CheckList checks={checks} onDelete={remove} />
          <button type="button" className="btn ghost small danger" onClick={removeAll}>
            {t('history.deleteAll')}
          </button>
        </>
      ) : (
        <div className="empty">
          <p className="muted">{t('history.empty')}</p>
          <Link className="btn primary" to="/check" viewTransition>
            {t('history.start')}
          </Link>
        </div>
      )}
    </div>
  )
}
