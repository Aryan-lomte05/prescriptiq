import React, { useState, useEffect } from 'react';
import { X, Download } from 'lucide-react';
import { Button } from './Button';
import { pwa, onInstallBannerReady } from '../../lib/pwa';
import { useTranslation } from '../../lib/i18n';

export const InstallBanner = () => {
  const [show, setShow] = useState(false);
  const { t } = useTranslation();

  useEffect(() => {
    // Register: show banner only when notifyFirstScanComplete() fires
    // (i.e., after the patient completes their first scan — not on first visit)
    onInstallBannerReady(() => {
      if (pwa.canInstall()) setShow(true);
    });
  }, []);

  if (!show) return null;

  const handleInstall = async () => {
    const accepted = await pwa.promptInstall();
    setShow(false);
    if (accepted) {
      // Request notification permission after install acceptance
      try { await pwa.subscribeToPush(); } catch {}
    }
  };

  return (
    <div
      role="dialog"
      aria-label="Install PrescriptIQ"
      style={{
        position: 'fixed',
        bottom: '90px',
        left: '16px',
        right: '16px',
        maxWidth: '448px',
        margin: '0 auto',
        backgroundColor: 'var(--color-surface)',
        borderRadius: 'var(--radius-card)',
        padding: '16px 20px',
        boxShadow: 'var(--shadow-xl)',
        display: 'flex',
        alignItems: 'center',
        gap: '14px',
        zIndex: 9999,
        border: '1px solid var(--color-primary)',
        animation: 'fadeInUp 0.4s cubic-bezier(0.34,1.56,0.64,1) both',
      }}
    >
      <div
        style={{
          width: 40, height: 40, borderRadius: 12,
          background: 'var(--color-primary)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        <Download size={20} color="#fff" />
      </div>
      <div style={{ flex: 1 }}>
        <h4 style={{ margin: 0, fontWeight: 700, fontSize: '0.9375rem', color: 'var(--color-text-main)' }}>
          {t('ui.installTitle')}
        </h4>
        <p
          className="text-muted text-sm"
          style={{ margin: '2px 0 0', fontSize: '0.8125rem' }}
        >
          {t('ui.installSub')}
        </p>
      </div>
      <Button size="sm" onClick={handleInstall} id="install-banner-btn">
        {t('ui.installBtn')}
      </Button>
      <button
        aria-label="Dismiss install banner"
        style={{
          position: 'absolute', top: -10, right: -10,
          background: 'var(--color-surface)',
          border: '1.5px solid var(--color-border)',
          borderRadius: '50%', width: 26, height: 26,
          cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center',
          color: 'var(--color-text-muted)',
        }}
        onClick={() => setShow(false)}
      >
        <X size={13} />
      </button>
    </div>
  );
};
