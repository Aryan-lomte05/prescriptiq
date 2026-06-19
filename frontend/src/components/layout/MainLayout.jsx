import React, { useState, useEffect, useRef } from 'react';
import './MainLayout.css';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { Home, Clock, ScanLine, Calendar, User, Sun, Moon, Laptop } from 'lucide-react';
import * as idb from 'idb-keyval';
import Lenis from 'lenis';
import { useTranslation } from '../../lib/i18n';

const NAV_ITEMS = [
  { id: 'home', icon: Home, label: 'Home', path: '/home' },
  { id: 'history', icon: Clock, label: 'History', path: '/history' },
  { id: 'scan', icon: ScanLine, label: 'Scan', path: '/intake', isPrimary: true },
  { id: 'schedule', icon: Calendar, label: 'Schedule', path: '/schedule' },
  { id: 'profile', icon: User, label: 'Profile', path: '/profile' }
];

export const MainLayout = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { lang, setLang } = useTranslation();
  const [theme, setTheme] = useState('system');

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
    let nextTheme = 'system';
    if (theme === 'system') nextTheme = 'light';
    else if (theme === 'light') nextTheme = 'dark';
    else if (theme === 'dark') nextTheme = 'system';

    setTheme(nextTheme);
    await idb.set('prescriptiq_theme_override', nextTheme);

    if (nextTheme === 'system') {
      document.documentElement.removeAttribute('data-theme');
    } else {
      document.documentElement.setAttribute('data-theme', nextTheme);
    }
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

  const getThemeIcon = () => {
    switch (theme) {
      case 'light': return <Sun size={14} />;
      case 'dark': return <Moon size={14} />;
      default: return <Laptop size={14} />;
    }
  };

  return (
    <div className="main-layout">
      <header className="layout-header">
        <div className="lang-segments">
          <button className={lang === 'en' ? 'active' : ''} onClick={() => setLang('en')}>EN</button>
          <button className={lang === 'hi' ? 'active' : ''} onClick={() => setLang('hi')}>हिं</button>
          <button className={lang === 'mr' ? 'active' : ''} onClick={() => setLang('mr')}>मरा</button>
        </div>
        <button 
          className="header-theme-toggle" 
          onClick={cycleTheme} 
          aria-label={`Cycle theme: current ${theme}`}
          title={`Theme: ${theme}`}
        >
          {getThemeIcon()}
        </button>
      </header>
      <main className="layout-content" ref={contentRef}>
        <Outlet />
      </main>
      <nav className="bottom-nav" role="navigation" aria-label="Main navigation">
        {NAV_ITEMS.map(item => {
          const Icon = item.icon;
          const isActive = location.pathname === item.path;
          if (item.isPrimary) {
            return (
              <button
                key={item.id}
                className="nav-fab"
                onClick={() => navigate(item.path)}
                aria-label="Scan prescription"
              >
                <span className="nav-fab-inner">
                  <Icon size={26} color="#fff" strokeWidth={2.5} />
                </span>
              </button>
            );
          }
          return (
            <button
              key={item.id}
              className={`nav-item${isActive ? ' nav-item--active' : ''}`}
              onClick={() => navigate(item.path)}
              aria-label={item.label}
            >
              <Icon size={22} strokeWidth={isActive ? 2.5 : 1.75} />
              <span className="nav-label">{item.label}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
};
