import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { ClipboardList, History, Info, ShieldAlert } from 'lucide-react'
import Lenis from 'lenis'
import Logo from './Logo.jsx'
import { useLang } from '../lib/i18n.jsx'
import { screens } from '../screens/load.js'

export const REPO_URL = 'https://github.com/Aryan-lomte05/prescriptiq'

const NAV = [
  { to: '/check', key: 'nav.check', tab: 'tab.check', icon: ClipboardList, load: screens.check },
  { to: '/history', key: 'nav.history', tab: 'tab.history', icon: History, load: screens.history },
  { to: '/sensitivities', key: 'nav.profile', tab: 'tab.profile', icon: ShieldAlert, load: screens.profile },
  { to: '/about', key: 'nav.about', tab: 'tab.about', icon: Info, load: screens.about },
]

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export default function Layout() {
  const { t, lang, setLang } = useLang()
  const { pathname } = useLocation()
  const lenis = useRef(null)
  const [scrolled, setScrolled] = useState(false)

  // Smooth scrolling (skipped for reduced motion and on touch, where native scroll is best).
  useEffect(() => {
    if (reducedMotion() || window.matchMedia('(pointer: coarse)').matches) return
    const l = new Lenis({ lerp: 0.11, wheelMultiplier: 0.95 })
    lenis.current = l
    let id
    const raf = (time) => {
      l.raf(time)
      id = requestAnimationFrame(raf)
    }
    id = requestAnimationFrame(raf)
    return () => {
      cancelAnimationFrame(id)
      l.destroy()
      lenis.current = null
    }
  }, [])

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    if (lenis.current) lenis.current.scrollTo(0, { immediate: true })
    else window.scrollTo(0, 0)
    document.getElementById('main')?.focus({ preventScroll: true })
  }, [pathname])

  return (
    <div className="shell">
      <a className="skip" href="#main">
        {t('nav.skip')}
      </a>
      <header className="top" data-scrolled={scrolled}>
        <div className="wrap">
          <Link to="/" className="brand" aria-label={t('nav.home')} viewTransition>
            <Logo />
            <span>PrescriptIQ</span>
          </Link>
          <nav className="nav" aria-label="Main">
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to} viewTransition onMouseEnter={n.load} onFocus={n.load}>
                {t(n.key)}
              </NavLink>
            ))}
          </nav>
          <button
            type="button"
            className="lang"
            onClick={() => setLang(lang === 'en' ? 'hi' : 'en')}
            aria-label={t('meta.switchLabel')}
            lang={lang === 'en' ? 'hi' : 'en'}
          >
            {t('meta.switch')}
          </button>
        </div>
      </header>

      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>

      <footer className="foot">
        <div className="wrap">
          <p>
            {t('footer.mrp')} {t('footer.notAdvice')}
          </p>
          <nav aria-label="Footer">
            <Link to="/about#data">{t('footer.sources')}</Link>
            <a href={REPO_URL} rel="noopener">
              {t('footer.code')}
            </a>
          </nav>
        </div>
      </footer>

      <nav className="tabs" aria-label="Main">
        {NAV.map(({ to, tab, icon: Icon, load }) => (
          <NavLink key={to} to={to} viewTransition onTouchStart={load}>
            <Icon aria-hidden="true" strokeWidth={1.9} />
            <span>{t(tab)}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  )
}
