// Tiny i18n: English ships in the main bundle, Hindi loads on first use.
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import en from '../i18n/en.js'

const KEY = 'prescriptiq.lang'
const LangContext = createContext(null)

function initialLang() {
  const saved = localStorage.getItem(KEY)
  if (saved === 'en' || saved === 'hi') return saved
  return navigator.language?.toLowerCase().startsWith('hi') ? 'hi' : 'en'
}

export function LangProvider({ children }) {
  const [lang, setLangState] = useState(initialLang)
  const [hiDict, setHiDict] = useState(null)
  const dict = lang === 'en' ? en : hiDict

  useEffect(() => {
    document.documentElement.lang = lang
    if (lang === 'hi' && !hiDict) import('../i18n/hi.js').then((m) => setHiDict(m.default))
  }, [lang, hiDict])

  const setLang = useCallback((l) => {
    localStorage.setItem(KEY, l)
    setLangState(l)
  }, [])

  const t = useCallback(
    (key, vars = {}) => {
      const v = (dict && dict[key]) ?? en[key]
      if (v == null) return key
      if (typeof v === 'function') return v(vars)
      return v.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? '')
    },
    [dict],
  )

  const value = useMemo(() => ({ lang, setLang, t, ready: !!dict }), [lang, setLang, t, dict])
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export const useLang = () => useContext(LangContext)

/** Error code -> sentence, falling back to the generic network message. */
// eslint-disable-next-line react-refresh/only-export-components
export function errorText(t, err) {
  const code = err?.code || err?.message
  const key = `err.${code}`
  const s = t(key)
  return s === key ? t('err.default') : s
}
