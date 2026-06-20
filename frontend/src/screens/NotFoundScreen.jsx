import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from '../lib/i18n';

export const NotFoundScreen = () => {
  const navigate = useNavigate();
  const { t } = useTranslation();

  return (
    <div className="transparency-card-screen" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100vh', padding: 24, textAlign: 'center' }}>
      <h1 className="font-display" style={{ fontSize: '3.5rem', marginBottom: 12, color: 'var(--color-primary)' }}>404</h1>
      <h2 style={{ fontSize: '1.25rem', marginBottom: 8, fontWeight: 700 }}>{t('notfound.title')}</h2>
      <p style={{ color: 'var(--color-text-muted)', fontSize: '0.9rem', marginBottom: 24, maxWidth: 300, lineHeight: 1.5 }}>
        {t('notfound.sub')}
      </p>
      <button className="btn btn-primary" onClick={() => navigate('/')} style={{ padding: '12px 24px' }}>
        {t('notfound.homeBtn')}
      </button>
    </div>
  );
};
