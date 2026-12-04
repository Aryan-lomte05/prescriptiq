import { useId, useState } from 'react'
import { Lock, Plus, X } from 'lucide-react'
import { getSensitivities, setSensitivities } from '../lib/store.js'
import { useLang } from '../lib/i18n.jsx'
import '../styles/pages.css'

// Groups the server expands to their members (see backend lib/profile_checker.py).
const COMMON = ['Penicillin', 'NSAIDs', 'Aspirin', 'Sulfa drugs', 'Cephalosporins', 'Fluoroquinolones',
  'Statins', 'ACE inhibitors', 'Codeine', 'Iodine']

export default function Profile() {
  const { t } = useLang()
  const id = useId()
  const [list, setList] = useState(getSensitivities)
  const [draft, setDraft] = useState('')

  const save = (next) => {
    setList(next)
    setSensitivities(next)
  }
  const has = (s) => list.some((x) => x.toLowerCase() === s.toLowerCase())
  const add = (s) => {
    const v = s.trim().slice(0, 60)
    if (v && !has(v) && list.length < 30) save([...list, v])
  }

  return (
    <div className="wrap narrow page">
      <header className="page-head">
        <h1>{t('profile.title')}</h1>
        <p>{t('profile.lede')}</p>
      </header>

      <form
        className="add-row"
        onSubmit={(e) => {
          e.preventDefault()
          add(draft)
          setDraft('')
        }}
      >
        <div className="field">
          <label htmlFor={id}>{t('profile.label')}</label>
          <input id={id} className="input" value={draft} placeholder={t('profile.placeholder')} maxLength={60}
            autoComplete="off" onChange={(e) => setDraft(e.target.value)} />
        </div>
        <button className="btn primary" type="submit" disabled={!draft.trim()}>
          <Plus aria-hidden="true" />
          {t('profile.add')}
        </button>
      </form>

      {list.length ? (
        <ul className="chips" aria-live="polite">
          {list.map((s) => (
            <li key={s} className="chip on">
              {s}
              <button type="button" onClick={() => save(list.filter((x) => x !== s))} aria-label={t('profile.remove', { name: s })}>
                <X aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{t('profile.none')}</p>
      )}

      <section className="common" aria-labelledby={`${id}-c`}>
        <h2 id={`${id}-c`}>{t('profile.common')}</h2>
        <ul className="chips">
          {COMMON.filter((s) => !has(s)).map((s) => (
            <li key={s}>
              <button type="button" className="chip" onClick={() => add(s)}>
                <Plus aria-hidden="true" />
                {s}
              </button>
            </li>
          ))}
        </ul>
      </section>

      <p className="note plain">
        <Lock aria-hidden="true" />
        <span>{t('profile.privacy')}</span>
      </p>
    </div>
  )
}
