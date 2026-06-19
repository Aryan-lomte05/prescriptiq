import React, { useState, useEffect, useRef } from 'react';
import './MainLayout.css';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { Home, Clock, ScanLine, Calendar, User, Sun, Moon, ChevronDown, MapPin, Download, Activity } from 'lucide-react';
import * as idb from 'idb-keyval';
import Lenis from 'lenis';
import { useTranslation } from '../../lib/i18n';
import { useAppState } from '../../hooks/useAppState';

const NAV_ITEMS = [
  { id: 'home', icon: Home, label: 'Home', path: '/home' },
  { id: 'history', icon: Clock, label: 'History', path: '/history' },
  { id: 'diagnostics', icon: Activity, label: 'Diag', path: '/diagnostics' },
  { id: 'scan', icon: ScanLine, label: 'Scan', path: '/intake', isPrimary: true },
  { id: 'kendras', icon: MapPin, label: 'Kendras', path: '/kendra' },
  { id: 'schedule', icon: Calendar, label: 'Schedule', path: '/schedule' },
  { id: 'export', icon: Download, label: 'Export', path: '/export' },
  { id: 'profile', icon: User, label: 'Profile', path: '/profile' }
];

const LANGUAGES = [
  { code: 'en', label: 'EN', nativeName: 'English' },
  { code: 'hi', label: 'हिं', nativeName: 'हिन्दी / Hindi' },
  { code: 'mr', label: 'मरा', nativeName: 'मराठी / Marathi' },
  { code: 'pa', label: 'ਪੰ', nativeName: 'ਪੰਜਾਬੀ / Punjabi' },
  { code: 'gu', label: 'ગુ', nativeName: 'ગુજરાતી / Gujarati' },
  { code: 'bn', label: 'বা', nativeName: 'বাংলা / Bengali' },
  { code: 'ta', label: 'த', nativeName: 'தமிழ் / Tamil' },
  { code: 'te', label: 'తె', nativeName: 'తెలుగు / Telugu' }
];

export const MainLayout = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { lang, setLang, t } = useTranslation();
  const { profile } = useAppState();
  const userName = profile?.basicInfo?.name?.split(' ')[0] || '';
  const [theme, setTheme] = useState('dark');
  const [langDropdownOpen, setLangDropdownOpen] = useState(false);
  const dropdownRef = useRef(null);

  // Close dropdown on click outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target)) {
        setLangDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    const getInitialTheme = async () => {
      const savedTheme = await idb.get('prescriptiq_theme_override');
      if (savedTheme) {
        setTheme(savedTheme);
      }
    };
    getInitialTheme();
  }, []);

  const cycleTheme = async () => {
    const nextTheme = theme === 'light' ? 'dark' : 'light';
    setTheme(nextTheme);
    await idb.set('prescriptiq_theme_override', nextTheme);
    document.documentElement.setAttribute('data-theme', nextTheme);
  };

  const contentRef = useRef(null);

  useEffect(() => {
    if (!contentRef.current) return;
    const lenis = new Lenis({
      wrapper: contentRef.current,
      content: contentRef.current,
      duration: 1.1,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
    });

    let animationFrameId;
    function raf(time) {
      lenis.raf(time);
      animationFrameId = requestAnimationFrame(raf);
    }

    animationFrameId = requestAnimationFrame(raf);

    return () => {
      cancelAnimationFrame(animationFrameId);
      lenis.destroy();
    };
  }, [location.pathname]);

  const getThemeIcon = () => theme === 'light' ? <Sun size={14} /> : <Moon size={14} />;

  return (
    <div className="main-layout">
      <header className="layout-header">
        {/* Subtle decorative botanical line-art — wrapped to scope clipping to this element only */}
        <div className="header-decor-wrap">
          <svg className="header-decor-left" width="80" height="44" viewBox="0 0 80 44" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M-10 10 C15 12, 35 25, 45 42 M12 18 C18 10, 28 12, 22 20 M26 22 C32 15, 38 20, 32 26"
                  stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" opacity="0.12" />
          </svg>
        </div>

        <div className="lang-dropdown-container" ref={dropdownRef}>
          <button 
            className="lang-dropdown-trigger" 
            onClick={() => setLangDropdownOpen(!langDropdownOpen)}
            aria-haspopup="listbox"
            aria-expanded={langDropdownOpen}
            aria-label={t('nav.langSelectAriaLabel')}
          >
            <span>{LANGUAGES.find(l => l.code === lang)?.label || lang.toUpperCase()}</span>
            <ChevronDown size={12} className={`dropdown-arrow ${langDropdownOpen ? 'open' : ''}`} />
          </button>

          {langDropdownOpen && (
            <div className="lang-dropdown-menu" role="listbox">
              {LANGUAGES.map(item => (
                <button
                  key={item.code}
                  role="option"
                  aria-selected={lang === item.code}
                  className={`lang-dropdown-item${lang === item.code ? ' lang-dropdown-item--active' : ''}`}
                  onClick={() => {
                    setLang(item.code);
                    setLangDropdownOpen(false);
                  }}
                >
                  <span className="lang-item-name">{item.nativeName}</span>
                  {lang === item.code && <span className="lang-item-check">✓</span>}
                </button>
              ))}
            </div>
          )}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', zIndex: 40 }}>
          <button 
            className="header-theme-toggle" 
            onClick={cycleTheme} 
            aria-label={t('nav.themeToggleAriaLabel', { theme })}
            title={t('nav.themeToggleTitle', { theme })}
          >
            {getThemeIcon()}
          </button>
          <div
            className="profile-avatar"
            onClick={() => navigate('/profile')}
            title={t('nav.profile')}
          >
            {userName ? userName[0].toUpperCase() : 'P'}
          </div>
        </div>
      </header>
      <main className="layout-content" ref={contentRef}>
        <Outlet />
      </main>
      {/* FAB floats above the nav bar, absolutely centred */}
      <div className="nav-fab-wrap">
        <button
          className="nav-fab"
          onClick={() => navigate('/intake')}
          aria-label="Scan prescription"
        >
          <span className="nav-fab-inner">
            <ScanLine size={26} color="#fff" strokeWidth={2.5} />
          </span>
        </button>
      </div>

      <nav className="bottom-nav" role="navigation" aria-label="Main navigation">
        <div className="nav-group nav-group--left">
          {NAV_ITEMS.filter(item => ['home', 'history', 'diagnostics', 'kendras'].includes(item.id)).map(item => {
            const Icon = item.icon;
            const isActive = location.pathname === item.path;
            return (
              <button
                key={item.id}
                className={`nav-item${isActive ? ' nav-item--active' : ''}`}
                onClick={() => navigate(item.path)}
                aria-label={t(`nav.${item.id}`)}
              >
                <Icon 
                  size={22} 
                  strokeWidth={isActive ? 2.5 : 1.75} 
                  fill={item.id === 'kendras' ? 'currentColor' : 'none'} 
                />
                <span className="nav-label">{t(`nav.${item.id}`)}</span>
              </button>
            );
          })}
        </div>

        {NAV_ITEMS.filter(item => item.isPrimary).map(item => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              className="nav-fab"
              onClick={() => navigate(item.path)}
              aria-label={t('nav.scanAriaLabel')}
            >
              <span className="nav-fab-inner">
                <Icon size={26} color="#fff" strokeWidth={2.5} />
              </span>
            </button>
          );
        })}

        <div className="nav-group nav-group--right">
          {NAV_ITEMS.filter(item => ['schedule', 'export', 'profile'].includes(item.id)).map(item => {
            const Icon = item.icon;
            const isActive = location.pathname === item.path;
            return (
              <button
                key={item.id}
                className={`nav-item${isActive ? ' nav-item--active' : ''}`}
                onClick={() => navigate(item.path)}
                aria-label={t(`nav.${item.id}`)}
              >
                <Icon 
                  size={22} 
                  strokeWidth={isActive ? 2.5 : 1.75} 
                  fill={item.id === 'kendras' ? 'currentColor' : 'none'} 
                />
                <span className="nav-label">{t(`nav.${item.id}`)}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
};
