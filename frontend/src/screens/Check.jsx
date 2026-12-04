import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { AlertTriangle, Camera, Keyboard, Mic, Plus, Square, X } from 'lucide-react'
import NameField from '../components/NameField.jsx'
import { api } from '../lib/api.js'
import { blobToBase64, canRecord, photoToBase64, startRecording } from '../lib/media.js'
import { errorText, useLang } from '../lib/i18n.jsx'
import { takePhoto } from '../lib/handoff.js'
import { getSensitivities, newId, saveCheck } from '../lib/store.js'
import { summarize, toRequest } from '../lib/summary.js'
import { useHealth } from '../lib/health.js'
import { screens } from './load.js'
import '../styles/check.css'

const MAX_SECONDS = 60
const MODES = [
  { id: 'photo', icon: Camera },
  { id: 'voice', icon: Mic },
  { id: 'type', icon: Keyboard },
]

let rowKey = 0
const blankRow = (m = {}) => ({
  key: ++rowKey,
  name: m.name || '',
  strength: m.strength || '',
  frequency: m.frequency || '',
  duration: m.duration || '',
  form: m.form || null,
  brand_id: null,
  flag: m.illegible ? 'illegible' : m.confidence === 'low' ? 'unclear' : null,
})

function ModeSwitch({ mode, setMode, modes }) {
  const { t } = useLang()
  return (
    <div className="modes" role="tablist">
      {modes.map(({ id, icon: Icon }) => (
        <button
          key={id}
          type="button"
          role="tab"
          aria-selected={mode === id}
          className="mode"
          onClick={() => setMode(id)}
        >
          <Icon aria-hidden="true" />
          {t(`check.mode.${id}`)}
        </button>
      ))}
    </div>
  )
}

function PhotoIntake({ onRows, busy, setBusy, error, setError }) {
  const { t } = useLang()
  const [preview, setPreview] = useState(null)

  const read = useCallback(
    async (file) => {
      setError(null)
      setBusy(true)
      setPreview((old) => {
        if (old) URL.revokeObjectURL(old)
        return URL.createObjectURL(file)
      })
      try {
        const b64 = await photoToBase64(file)
        const r = await api.ocr(b64)
        onRows(r.medicines.map(blankRow))
      } catch (e) {
        setError(e)
      } finally {
        setBusy(false)
      }
    },
    [onRows, setBusy, setError],
  )

  // A photo picked on the home screen arrives here.
  useEffect(() => {
    const f = takePhoto()
    if (f) Promise.resolve().then(() => read(f))
  }, [read])

  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview])

  return (
    <div className="intake">
      {preview && (
        <div className="preview" data-busy={busy}>
          <img src={preview} alt="" />
          {busy && <span className="scanline" aria-hidden="true" />}
        </div>
      )}
      {busy ? (
        <p className="status" role="status">
          <span className="spin" aria-hidden="true" />
          {t('check.photo.reading')}
        </p>
      ) : (
        <>
          <label className="btn primary block">
            <Camera aria-hidden="true" />
            {t('check.photo.button')}
            <input
              type="file"
              accept="image/*"
              capture="environment"
              className="visually-hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                e.target.value = ''
                if (f) read(f)
              }}
            />
          </label>
          <p className="muted small">{t('check.photo.hint')}</p>
        </>
      )}
      {error && <ErrorNote error={error} />}
      <p className="tiny muted">{t('check.photo.privacy')}</p>
    </div>
  )
}

function VoiceIntake({ onRows, busy, setBusy, error, setError, setHeard }) {
  const { t, lang } = useLang()
  const [left, setLeft] = useState(null) // seconds left while recording
  const rec = useRef(null)
  const timer = useRef(null)

  const finish = useCallback(async () => {
    clearInterval(timer.current)
    const r = rec.current
    rec.current = null
    setLeft(null)
    if (!r) return
    setBusy(true)
    try {
      const { blob, ext } = await r.stop()
      const res = await api.voice(await blobToBase64(blob), `speech.${ext}`, lang === 'hi' ? 'hi' : 'auto')
      setHeard(res.transcript)
      if (!res.medicines?.length) throw new Error('NO_MEDICINES')
      onRows(res.medicines.map(blankRow))
    } catch (e) {
      setError(e)
    } finally {
      setBusy(false)
    }
  }, [lang, onRows, setBusy, setError, setHeard])

  const start = async () => {
    setError(null)
    setHeard('')
    try {
      rec.current = await startRecording()
    } catch {
      setError(new Error('MIC_DENIED'))
      return
    }
    const end = Date.now() + MAX_SECONDS * 1000
    setLeft(MAX_SECONDS)
    timer.current = setInterval(() => {
      const s = Math.ceil((end - Date.now()) / 1000)
      if (s <= 0) finish()
      else setLeft(s)
    }, 250)
  }

  const cancel = () => {
    clearInterval(timer.current)
    rec.current?.cancel()
    rec.current = null
    setLeft(null)
  }

  useEffect(() => () => {
    clearInterval(timer.current)
    rec.current?.cancel()
  }, [])

  if (!canRecord()) return <p className="note plain">{t('check.voice.unsupported')}</p>

  return (
    <div className="intake">
      <p className="muted">{t('check.voice.hint')}</p>
      {busy ? (
        <p className="status" role="status">
          <span className="spin" aria-hidden="true" />
          {t('check.voice.working')}
        </p>
      ) : left != null ? (
        <div className="recording">
          <div className="level" aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
            <i />
          </div>
          <p role="status" aria-live="polite">
            {t('check.voice.recording', { left })}
          </p>
          <div className="row-actions">
            <button type="button" className="btn primary" onClick={finish}>
              <Square aria-hidden="true" />
              {t('check.voice.stop')}
            </button>
            <button type="button" className="btn ghost" onClick={cancel}>
              {t('check.voice.cancel')}
            </button>
          </div>
        </div>
      ) : (
        <button type="button" className="btn primary block" onClick={start}>
          <Mic aria-hidden="true" />
          {t('check.voice.start')}
        </button>
      )}
      {error && <ErrorNote error={error} />}
    </div>
  )
}

function ErrorNote({ error }) {
  const { t } = useLang()
  return (
    <p className="note check" role="alert">
      <AlertTriangle aria-hidden="true" />
      <span>{errorText(t, error)}</span>
    </p>
  )
}

function MedicineRow({ row, index, update, remove, canRemove, autoFocus }) {
  const { t } = useLang()
  const set = (patch) => update(row.key, patch)
  return (
    <li className="med-row sheet" data-flag={row.flag || undefined}>
      {row.flag && (
        <p className="row-flag">
          <AlertTriangle aria-hidden="true" />
          {t(row.flag === 'illegible' ? 'review.illegible' : 'review.unclear')}
        </p>
      )}
      <div className="row-main">
        <NameField
          value={row.name}
          label={`${index + 1}. ${t('review.name')}`}
          placeholder={t('review.namePlaceholder')}
          autoFocus={autoFocus}
          onChange={(name) => set({ name, brand_id: null })}
          onPick={(it) => set({ name: it.name, brand_id: it.id, strength: '', flag: null })}
        />
        {canRemove && (
          <button
            type="button"
            className="icon-btn"
            onClick={() => remove(row.key)}
            aria-label={t('review.remove', { name: row.name })}
          >
            <X aria-hidden="true" />
          </button>
        )}
      </div>
      <div className="row-detail">
        <Field label={t('review.strength')} value={row.strength} placeholder={t('review.strengthPlaceholder')}
          onChange={(strength) => set({ strength, brand_id: null })} />
        <Field label={t('review.frequency')} value={row.frequency} placeholder={t('review.frequencyPlaceholder')}
          onChange={(frequency) => set({ frequency })} />
        <Field label={t('review.duration')} value={row.duration} placeholder={t('review.durationPlaceholder')}
          onChange={(duration) => set({ duration })} />
      </div>
    </li>
  )
}

function Field({ label, value, onChange, placeholder }) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} className="input" value={value} placeholder={placeholder} autoComplete="off"
        onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

export default function Check() {
  const { t } = useLang()
  const navigate = useNavigate()
  const health = useHealth()
  const [params, setParams] = useSearchParams()
  const reading = health?.ocr_configured !== false
  const modes = reading ? MODES : MODES.filter((m) => m.id === 'type')
  const requested = params.get('mode')
  const mode = modes.some((m) => m.id === requested) ? requested : reading ? 'photo' : 'type'

  const [rows, setRows] = useState(() => (mode === 'type' ? [blankRow()] : []))
  const [source, setSource] = useState(mode)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [heard, setHeard] = useState('')
  const [looking, setLooking] = useState(false)
  const [lookError, setLookError] = useState(null)

  useEffect(() => {
    screens.result()
  }, [])

  const setMode = (m) => {
    setError(null)
    setHeard('')
    setParams({ mode: m }, { replace: true })
    setSource(m)
    setRows(m === 'type' ? [blankRow()] : [])
  }

  const onRows = useCallback(
    (list) => {
      setSource(mode)
      setRows(list.length ? list : [blankRow()])
    },
    [mode],
  )

  const update = useCallback((key, patch) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r))), [])
  const remove = useCallback((key) => setRows((rs) => rs.filter((r) => r.key !== key)), [])
  const filled = rows.filter((r) => r.name.trim())

  const submit = async (e) => {
    e.preventDefault()
    if (!filled.length) {
      setLookError(new Error('EMPTY'))
      return
    }
    setLooking(true)
    setLookError(null)
    try {
      const inputs = filled.map((r) => ({ ...toRequest(r) }))
      const response = await api.resolve(inputs, getSensitivities())
      const check = {
        id: newId(),
        createdAt: new Date().toISOString(),
        source,
        inputs,
        response,
      }
      check.monthlySaving = summarize(response, inputs).monthlySaving
      await saveCheck(check)
      navigate(`/c/${check.id}`, { viewTransition: true })
    } catch (err) {
      setLookError(err)
      setLooking(false)
    }
  }

  const showReview = rows.length > 0
  // Switching is offered until there is something to lose.
  const canSwitch = modes.length > 1 && (!showReview || (source === 'type' && !filled.length))

  return (
    <div className="wrap narrow check-screen">
      {!showReview && (
        <header className="page-head">
          <h1>{t('check.title')}</h1>
        </header>
      )}

      {canSwitch && <ModeSwitch mode={mode} setMode={setMode} modes={modes} />}

      {!showReview && mode === 'photo' && (
        <PhotoIntake onRows={onRows} busy={busy} setBusy={setBusy} error={error} setError={setError} />
      )}
      {!showReview && mode === 'voice' && (
        <VoiceIntake onRows={onRows} busy={busy} setBusy={setBusy} error={error} setError={setError} setHeard={setHeard} />
      )}

      {showReview && (
        <form className="review" onSubmit={submit} noValidate>
          <div className="page-head">
            <h1>{t('review.title')}</h1>
            <p>{t('review.lede')}</p>
          </div>
          {heard && (
            <p className="heard">
              <span>{t('check.voice.heard')}</span> “{heard}”
            </p>
          )}
          <ol className="med-rows">
            {rows.map((r, i) => (
              <MedicineRow
                key={r.key}
                row={r}
                index={i}
                update={update}
                remove={remove}
                canRemove={rows.length > 1}
                autoFocus={source === 'type' && i === rows.length - 1 && i > 0}
              />
            ))}
          </ol>
          <p className="tiny muted">{t('review.frequencyHelp')}</p>
          <button type="button" className="btn ghost" onClick={() => setRows((rs) => [...rs, blankRow()])}>
            <Plus aria-hidden="true" />
            {t('review.add')}
          </button>

          <div className="submit-bar">
            {lookError && (
              <p className="note check" role="alert">
                <AlertTriangle aria-hidden="true" />
                <span>{lookError.message === 'EMPTY' ? t('review.empty') : errorText(t, lookError)}</span>
              </p>
            )}
            <button type="submit" className="btn primary block" disabled={looking}>
              {looking ? (
                <>
                  <span className="spin" aria-hidden="true" />
                  {t('review.looking', { n: filled.length })}
                </>
              ) : (
                t('review.submit')
              )}
            </button>
            {source !== 'type' && (
              <button
                type="button"
                className="btn ghost small"
                onClick={() => {
                  setRows([])
                  setHeard('')
                }}
              >
                {t('review.startOver')}
              </button>
            )}
          </div>
        </form>
      )}
    </div>
  )
}
