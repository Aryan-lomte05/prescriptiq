import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Download, FileText, CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react';
import { useAppState } from '../hooks/useAppState';
import { api } from '../lib/api';
import { Card } from '../components/ui/Card';
import './ExportScreen.css';

export const ExportScreen = () => {
  const navigate = useNavigate();
  const { history, profile } = useAppState();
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
      const date = new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });
      a.download = `PrescriptIQ_History_${date}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      
      setToast({ show: true, message: 'PDF downloaded successfully.' });
      setTimeout(() => {
        setToast({ show: false, message: '' });
      }, 3000);
    } catch (err) {
      console.error("PDF export failed:", err);
      setToast({ show: true, message: 'Failed to download PDF report.' });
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
        <button className="back-btn" onClick={() => navigate('/home')} aria-label="Go back">
          <ChevronLeft size={22} />
        </button>
        <h1 className="screen-title font-display">Export History</h1>
        <div style={{ width: 40 }} />
      </header>

      <div className="export-content">
        {!hasHistory ? (
          <div className="export-empty-state">
            <Card padding="lg" className="export-card">
              <div className="export-warning-container">
                <AlertTriangle size={32} color="var(--color-amber)" className="export-warning-icon" />
                <p className="export-warning-text font-body">
                  No prescription history to export yet. Scan your first prescription to get started.
                </p>
              </div>
              <button 
                className="btn btn-primary btn-full mt-4" 
                onClick={() => navigate('/intake')}
              >
                Scan Now
              </button>
            </Card>
          </div>
        ) : (
          <div className="export-active-state">
            <Card padding="lg" className="export-card">
              <div className="export-info-header">
                <FileText size={40} className="export-doc-icon text-primary" />
                <h3 className="font-display export-card-title">Prescription History Report</h3>
                <p className="export-card-subtitle text-sm">
                  Generate a structured PDF report containing your entire prescription history.
                </p>
              </div>

              <div className="export-details-list font-body">
                <h4 className="font-semibold text-sm">Report Contents:</h4>
                <ul>
                  <li>
                    <span className="bullet">✓</span>
                    <span><b>Cover Page:</b> Patient information, report date, and important safety disclaimers.</span>
                  </li>
                  <li>
                    <span className="bullet">✓</span>
                    <span><b>Savings Summary:</b> Total spent on brand-name medications vs generic alternatives and lifetime savings.</span>
                  </li>
                  <li>
                    <span className="bullet">✓</span>
                    <span><b>Most Prescribed Compositions:</b> A breakdown of your top 5 most frequently used salts.</span>
                  </li>
                  <li>
                    <span className="bullet">✓</span>
                    <span><b>Timeline breakdown:</b> A monthly breakdown of scanned prescriptions with original and generic prices, source database names, and data version dates for every figure.</span>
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
                    <span>Generating PDF...</span>
                  </>
                ) : (
                  <>
                    <Download size={20} />
                    <span>Download PDF</span>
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
