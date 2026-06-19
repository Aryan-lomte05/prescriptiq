import React, { useState, useEffect } from 'react';
import { Download } from 'lucide-react';
import { Button } from './Button';
import { pwa } from '../../lib/pwa';
import { useTranslation } from '../../lib/i18n';

export const InstallBanner = () => {
  const [show, setShow] = useState(false);
  const { t } = useTranslation();

  useEffect(() => {
    // Check periodically if prompt is available, since the event can fire at any time
    const interval = setInterval(() => {
      if (pwa.canInstall()) {
        setShow(true);
        clearInterval(interval);
      }
    }, 2000);

    return () => clearInterval(interval);
  }, []);

  if (!show) return null;

  const handleInstall = async () => {
    const accepted = await pwa.promptInstall();
    if (accepted) {
      setShow(false);
      // We can also ask for push notification here once installed
      pwa.subscribeToPush();
    }
  };

  return (
    <div style={{
      position: 'fixed',
      bottom: '80px', // above nav bar if present
      left: '16px',
      right: '16px',
      backgroundColor: 'var(--color-surface)',
      borderRadius: 'var(--radius-card)',
      padding: '16px',
      boxShadow: '0 4px 20px rgba(0,0,0,0.1)',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'space-between',
      zIndex: 9999,
      border: '1px solid var(--color-primary-light)'
    }}>
      <div>
        <h4 style={{ margin: 0, fontWeight: 600 }}>{t('ui.installTitle')}</h4>
        <p className="text-muted text-sm" style={{ margin: '4px 0 0 0' }}>{t('ui.installSub')}</p>
      </div>
      <Button size="sm" onClick={handleInstall}><Download size={14} style={{ marginRight: 4 }}/> {t('ui.installBtn')}</Button>
      <button 
        style={{ position: 'absolute', top: -10, right: -10, background: 'var(--color-surface)', border: '1px solid #ddd', borderRadius: '50%', width: 24, height: 24, cursor: 'pointer' }}
        onClick={() => setShow(false)}
      >
        ✕
      </button>
    </div>
  );
};
