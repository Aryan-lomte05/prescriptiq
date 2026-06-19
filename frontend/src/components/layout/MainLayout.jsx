import React from 'react';
import './MainLayout.css';
import { Outlet, useNavigate, useLocation } from 'react-router-dom';
import { Home, Clock, Plus, Calendar, User } from 'lucide-react';

const NAV_ITEMS = [
  { id: 'home', icon: Home, label: 'Home', path: '/home' },
  { id: 'history', icon: Clock, label: 'History', path: '/history' },
  { id: 'scan', icon: Plus, label: 'Scan', path: '/intake', isPrimary: true },
  { id: 'schedule', icon: Calendar, label: 'Schedule', path: '/schedule' },
  { id: 'profile', icon: User, label: 'Profile', path: '/profile' }
];

export const MainLayout = () => {
  const navigate = useNavigate();
  const location = useLocation();

  return (
    <div className="main-layout">
      <main className="layout-content">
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
