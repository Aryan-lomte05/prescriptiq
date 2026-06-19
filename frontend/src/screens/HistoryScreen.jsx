import React, { useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, TrendingDown, ChevronRight } from 'lucide-react';
import { Chart } from 'chart.js/auto';
import { useAppState } from '../hooks/useAppState';
import './HistoryScreen.css';
import { FileText } from 'lucide-react';

const BADGE_COLORS = {
  matched: { bg: 'var(--color-primary-light)', color: 'var(--color-primary)' },
  none: { bg: 'var(--color-surface-2)', color: 'var(--color-text-muted)' }
};

export const HistoryScreen = () => {
  const navigate = useNavigate();
  const { history } = useAppState();
  const chartRef = useRef(null);
  const chartInstance = useRef(null);

  if (history.length === 0) {
    return (
      <div className="history-screen">
        <div className="screen-header">
          <button className="back-btn" onClick={() => navigate('/home')}>
            <ChevronLeft size={22} />
          </button>
          <h2 className="font-display" style={{ fontSize: '1.75rem' }}>History</h2>
          <div style={{ width: 40 }} />
        </div>
        <div className="flex flex-col items-center justify-center flex-1 p-4 text-center">
          <FileText size={48} className="text-primary mb-4" />
          <h3 className="font-display text-2xl mb-2">No History Yet</h3>
          <p className="text-muted mb-4">Your prescription history will appear here after your first scan.</p>
          <button className="btn btn-primary" onClick={() => navigate('/intake')}>
            Scan First Prescription
          </button>
        </div>
      </div>
    );
  }

  const lifetimeSavings = useMemo(() =>
    history.reduce((acc, h) => acc + (h.savings || 0), 0), [history]);

  // Group history by month
  const groupedHistory = useMemo(() => {
    const groups = {};
    history.forEach(rec => {
      const d = rec.date ? new Date(rec.date) : new Date(rec.timestamp);
      const key = d.toLocaleString('en-IN', { month: 'long', year: 'numeric' });
      if (!groups[key]) groups[key] = { month: key, records: [], totalSaved: 0 };
      groups[key].records.push(rec);
      groups[key].totalSaved += (rec.savings || 0);
    });
    return Object.values(groups);
  }, [history]);

  // Monthly chart data from history
  const chartData = useMemo(() => {
    const byMonth = {};
    history.forEach(rec => {
      const d = rec.date ? new Date(rec.date) : new Date(rec.timestamp || Date.now());
      const key = d.toLocaleString('en-IN', { month: 'short' });
      byMonth[key] = (byMonth[key] || 0) + (rec.savings || 0);
    });
    return byMonth;
  }, [history]);

  useEffect(() => {
    if (!chartRef.current) return;
    if (chartInstance.current) chartInstance.current.destroy();
    const labels = Object.keys(chartData).slice(-5);
    const saved = labels.map(l => chartData[l] || 0);
    const spent = labels.map((_, i) => (saved[i] ? Math.round(saved[i] * 0.6) : 0));
    chartInstance.current = new Chart(chartRef.current, {
      type: 'bar',
      data: {
        labels,
        datasets: [
          {
            label: 'Amount Saved',
            data: saved,
            backgroundColor: '#d97706',
            borderRadius: 6,
            stack: 'group'
          },
          {
            label: 'Amount Spent',
            data: spent,
            backgroundColor: 'var(--color-border)',
            borderRadius: 6,
            stack: 'group'
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { stacked: true, grid: { display: false }, border: { display: false } },
          y: { stacked: true, beginAtZero: true, display: false }
        },
        plugins: {
          legend: {
            position: 'bottom',
            labels: { usePointStyle: true, boxWidth: 8, font: { family: 'Satoshi', size: 12 } }
          }
        },
        animation: { duration: 1200, easing: 'easeOutQuart' }
      }
    });
    return () => { if (chartInstance.current) chartInstance.current.destroy(); };
  }, [chartData]);

  return (
    <div className="history-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.75rem' }}>History</h2>
        <div style={{ width: 40 }} />
      </div>

      {lifetimeSavings > 0 && (
        <div className="history-savings-banner">
          <TrendingDown size={18} color="var(--color-amber)" />
          <span style={{ fontFamily: 'var(--font-body)', fontSize: '0.9rem' }}>
            Lifetime Savings:{' '}
            <strong className="text-amber">₹{lifetimeSavings.toLocaleString('en-IN')}</strong>
          </span>
        </div>
      )}

      <div className="history-content">
        {history.length > 0 && (
          <div className="history-chart-wrap">
            <canvas ref={chartRef} />
          </div>
        )}

        {groupedHistory.length === 0 ? (
          <div className="history-empty">
            <h3>No prescriptions yet</h3>
            <p style={{ marginBottom: 20 }}>Scan your first prescription to start tracking your savings.</p>
            <button className="btn btn-primary" onClick={() => navigate('/intake')}>
              Scan Now
            </button>
          </div>
        ) : (
          groupedHistory.map((group, i) => (
            <div key={i} className="history-month-group">
              <div className="month-header">
                <h3 className="month-title">{group.month}</h3>
                {group.totalSaved > 0 && (
                  <span className="month-saved">Saved ₹{group.totalSaved.toLocaleString('en-IN')}</span>
                )}
              </div>
              <div className="month-timeline">
                {group.records.map((rec, j) => {
                  const hasGeneric = (rec.savings || 0) > 0;
                  const d = rec.date ? new Date(rec.date) : new Date(rec.timestamp);
                  const dateStr = d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
                  return (
                    <div key={j} className="timeline-item">
                      <div className="timeline-dot-wrap">
                        <div className={`timeline-dot ${hasGeneric ? 'teal' : 'amber'}`} />
                        {j < group.records.length - 1 && <div className="timeline-line" />}
                      </div>
                      <div
                        className="timeline-card card card-pad-sm card-clickable"
                        onClick={() => navigate('/card', { state: { prescriptionData: rec } })}
                      >
                        <div className="tl-card-header">
                          <span className="tl-date">{dateStr}</span>
                          <span style={{
                            fontSize: '0.7rem', fontWeight: 600,
                            padding: '2px 8px', borderRadius: 999,
                            background: hasGeneric ? 'var(--color-primary-light)' : 'var(--color-surface-2)',
                            color: hasGeneric ? 'var(--color-primary)' : 'var(--color-text-muted)'
                          }}>
                            {hasGeneric ? 'Generic Matched' : 'No Match'}
                          </span>
                        </div>
                        <div className="tl-symptoms">{rec.symptoms || 'General checkup'}</div>
                        <div className="tl-meds">{(rec.medicines || []).length} Medicines</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
