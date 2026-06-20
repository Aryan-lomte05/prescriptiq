import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Download, FileText, CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react';
import { useAppState } from '../hooks/useAppState';
import { api } from '../lib/api';
import { Card } from '../components/ui/Card';
import { useTranslation } from '../lib/i18n';
import './ExportScreen.css';

export const ExportScreen = () => {
  const navigate = useNavigate();
  const { history, profile } = useAppState();
  const { lang, t, localeStr } = useTranslation();
  const [downloading, setDownloading] = useState(false);
  const [toast, setToast] = useState({ show: false, message: '' });

  const handleDownload = async () => {
    if (downloading) return;
    setDownloading(true);
    try {
      const patientName = profile?.basicInfo?.name || '';
      const pdfData = await api.exportHistoryPdf(history, patientName);
      const pdfBlob = new Blob([pdfData], { type: 'application/pdf' });
      const url = window.URL.createObjectURL(pdfBlob);
      const a = document.createElement('a');
      a.href = url;
      const date = new Date().toLocaleDateString(localeStr, { day: 'numeric', month: 'long', year: 'numeric' });
      a.download = `PrescriptIQ_History_${date}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      
      setToast({ show: true, message: t('export.toastSuccess') });
      setTimeout(() => {
        setToast({ show: false, message: '' });
      }, 3000);
    } catch (err) {
      console.error("PDF export failed:", err);
      setToast({ show: true, message: t('export.toastFailure') });
      setTimeout(() => {
        setToast({ show: false, message: '' });
      }, 3000);
    } finally {
      setDownloading(false);
    }
  };

  const hasHistory = history && history.length > 0;

  return (
    <div className="export-screen">
      <header className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')} aria-label={t('export.backBtnAria')}>
          <ChevronLeft size={22} />
        </button>
        <h1 className="screen-title font-display">{t('export.title')}</h1>
        <div style={{ width: 40 }} />
      </header>

      <div className="export-content">
        {!hasHistory ? (
          <div className="export-empty-state">
            <Card padding="lg" className="export-card">
              <div className="export-warning-container">
                <AlertTriangle size={32} color="var(--color-amber)" className="export-warning-icon" />
                <p className="export-warning-text font-body">
                  {t('export.noHistoryText')}
                </p>
              </div>
              <button 
                className="btn btn-primary btn-full mt-4" 
                onClick={() => navigate('/intake')}
              >
                {t('export.scanNow')}
              </button>
            </Card>
          </div>
        ) : (
          <div className="export-active-state">
            <Card padding="lg" className="export-card">
              <div className="export-info-header">
                <FileText size={40} className="export-doc-icon text-primary" />
                <h3 className="font-display export-card-title">{t('export.reportTitle')}</h3>
                <p className="export-card-subtitle text-sm">
                  {t('export.reportSubtitle')}
                </p>
              </div>

              <div className="export-details-list font-body">
                <h4 className="font-semibold text-sm">{t('export.contentsHeader')}</h4>
                <ul>
                  <li>
                    <span className="bullet">✓</span>
                    <span dangerouslySetInnerHTML={{ __html: t('export.contents.coverPage') }} />
                  </li>
                  <li>
                    <span className="bullet">✓</span>
                    <span dangerouslySetInnerHTML={{ __html: t('export.contents.savingsSummary') }} />
                  </li>
                  <li>
                    <span className="bullet">✓</span>
                    <span dangerouslySetInnerHTML={{ __html: t('export.contents.mostPrescribed') }} />
                  </li>
                  <li>
                    <span className="bullet">✓</span>
                    <span dangerouslySetInnerHTML={{ __html: t('export.contents.timelineBreakdown') }} />
                  </li>
                </ul>
              </div>

              <button
                className="btn btn-primary btn-full btn-export-download mt-6"
                onClick={handleDownload}
                disabled={downloading}
                style={{ height: '56px' }}
              >
                {downloading ? (
                  <>
                    <Loader2 className="animate-spin" size={20} />
                    <span>{t('export.generatingPdf')}</span>
                  </>
                ) : (
                  <>
                    <Download size={20} />
                    <span>{t('export.downloadPdf')}</span>
                  </>
                )}
              </button>
            </Card>
          </div>
        )}
      </div>

      {toast.show && (
        <div className="export-toast fade-in-up">
          <CheckCircle2 size={16} color="var(--color-success)" />
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  );
};
