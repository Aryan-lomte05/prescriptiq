import React, { useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, TrendingDown, ChevronRight, BarChart2 } from 'lucide-react';
import { Chart } from 'chart.js/auto';
import { useAppState } from '../hooks/useAppState';
import { Skeleton } from '../components/ui/Skeleton';
import { useTranslation } from '../lib/i18n';
import './HistoryScreen.css';
import { FileText } from 'lucide-react';

export const HistoryScreen = () => {
  const navigate = useNavigate();
  const { history, loading: appLoading } = useAppState();
  const { t, lang, localeStr } = useTranslation();
  const chartRef = useRef(null);
  const chartInstance = useRef(null);

  const lifetimeSavings = useMemo(
    () => history.reduce((acc, h) => acc + (h.savings || 0), 0),
    [history]
  );

  // Group history by month — sorted newest first
  const groupedHistory = useMemo(() => {
    const groups = {};
    history.forEach(rec => {
      const d = rec.date ? new Date(rec.date) : new Date(rec.timestamp || Date.now());
      const key = d.toLocaleString(localeStr, { month: 'long', year: 'numeric' });
      if (!groups[key]) {
        groups[key] = { month: key, records: [], totalSaved: 0, sortKey: d.getTime() };
      }
      groups[key].records.push(rec);
      groups[key].totalSaved += rec.savings || 0;
    });
    // Sort groups newest first
    return Object.values(groups).sort((a, b) => b.sortKey - a.sortKey);
  }, [history, localeStr]);

  // Top-5 most-prescribed compositions
  const topCompositions = useMemo(() => {
    const compCount = {};
    history.forEach(rec => {
      (rec.medicines || []).forEach(m => {
        const comp = m.composition || m.name || 'Unknown';
        // Shorten long compositions
        const display = comp.length > 40 ? comp.slice(0, 38) + '…' : comp;
        compCount[display] = (compCount[display] || 0) + 1;
      });
    });
    return Object.entries(compCount)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .map(([name, count]) => ({ name, count }));
  }, [history]);

  // Monthly chart data
  const chartData = useMemo(() => {
    const byMonth = {};
    const byMonthKey = {};
    history.forEach(rec => {
      const d = rec.date ? new Date(rec.date) : new Date(rec.timestamp || Date.now());
      const label = d.toLocaleString(localeStr, { month: 'short', year: '2-digit' });
      const ts = new Date(d.getFullYear(), d.getMonth(), 1).getTime();
      if (!byMonthKey[label]) {
        byMonthKey[label] = ts;
        byMonth[label] = { saved: 0, spent: 0 };
      }
      byMonth[label].saved += rec.savings || 0;
      byMonth[label].spent += (rec.medicines || []).reduce((a, m) => a + (m.brandedPrice || 0) * (m.duration_days || 5), 0);
    });

    // Sort chronologically
    const sorted = Object.entries(byMonth)
      .sort((a, b) => (byMonthKey[a[0]] || 0) - (byMonthKey[b[0]] || 0))
      .slice(-6);

    return {
      labels: sorted.map(([k]) => k),
      saved: sorted.map(([, v]) => Math.round(v.saved)),
      spent: sorted.map(([, v]) => Math.round(v.spent)),
    };
  }, [history, localeStr]);

  useEffect(() => {
    if (!chartRef.current || chartData.labels.length === 0) return;
    if (chartInstance.current) chartInstance.current.destroy();

    chartInstance.current = new Chart(chartRef.current, {
      type: 'bar',
      data: {
        labels: chartData.labels,
        datasets: [
          {
            label: t('history.chart.genericSaving'),
            data: chartData.saved,
            backgroundColor: '#d97706',
            borderRadius: 6,
            borderSkipped: false,
            stack: 'group',
          },
          {
            label: t('history.chart.netSpend'),
            data: chartData.spent,
            backgroundColor: 'var(--color-border)',
            borderRadius: 6,
            borderSkipped: false,
            stack: 'group',
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            stacked: true,
            grid: { display: false },
            border: { display: false },
            ticks: { font: { family: 'Satoshi, Inter, sans-serif', size: 11 } },
          },
          y: {
            stacked: true,
            beginAtZero: true,
            display: false,
          },
        },
        plugins: {
          legend: {
            position: 'bottom',
            labels: {
              usePointStyle: true,
              boxWidth: 8,
              font: { family: 'Satoshi, Inter, sans-serif', size: 12 },
            },
          },
          tooltip: {
            callbacks: {
              label: ctx => `${ctx.dataset.label}: ₹${Math.round(ctx.raw).toLocaleString('en-IN')}`,
            },
          },
        },
        animation: { duration: 1200, easing: 'easeOutQuart' },
      },
    });

    return () => { if (chartInstance.current) chartInstance.current.destroy(); };
  }, [chartData]);

  if (appLoading) {
    return (
      <div className="history-screen" style={{ padding: 20 }}>
        <Skeleton height="52px" style={{ marginBottom: 20 }} />
        <Skeleton height="80px" style={{ marginBottom: 16 }} />
        <Skeleton height="160px" />
      </div>
    );
  }

  return (
    <div className="history-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')} aria-label="Go back">
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.75rem' }}>{t('history.title')}</h2>
        <div style={{ width: 40 }} />
      </div>

      {/* Sticky savings banner */}
      {lifetimeSavings > 0 && (
        <div className="history-savings-banner">
          <TrendingDown size={18} color="var(--color-amber)" />
          <span>
            {t('history.totalSaved')}{' '}
            <strong className="text-amber">₹{lifetimeSavings.toLocaleString('en-IN')}</strong>
            {' '}{t('history.acrossCount', { count: history.length, plural: history.length !== 1 ? 's' : '' })}
          </span>
        </div>
      )}

      <div className="history-content">
        {/* Monthly Chart */}
        {chartData.labels.length > 0 && (
          <div className="history-chart-section">
            <p className="section-label">
              <BarChart2 size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} />
              {t('history.monthlySpend')}
            </p>
            <div className="history-chart-wrap">
              <canvas ref={chartRef} />
            </div>
          </div>
        )}

        {/* Top Compositions */}
        {topCompositions.length > 0 && (
          <div className="compositions-section">
            <p className="section-label">{t('history.mostPrescribed')}</p>
            <div className="compositions-chips">
              {topCompositions.map((c, i) => (
                <span
                  key={i}
                  className={`composition-chip ${i === 0 ? 'chip-primary' : i % 2 === 0 ? 'chip-teal' : 'chip-amber'}`}
                >
                  {c.name}
                  <span className="chip-count">×{c.count}</span>
                </span>
              ))}
            </div>
          </div>
        )}

        {/* Timeline */}
        {groupedHistory.length === 0 ? (
          <div className="history-empty">
            <div className="history-empty-illustration">
              <svg viewBox="0 0 120 120" width="96" height="96">
                <circle cx="60" cy="60" r="56" fill="var(--color-primary-light)" />
                <rect x="38" y="32" width="44" height="56" rx="6" fill="var(--color-surface)" stroke="var(--color-primary)" strokeWidth="3" />
                <line x1="48" y1="48" x2="72" y2="48" stroke="var(--color-primary)" strokeWidth="3" strokeLinecap="round" />
                <line x1="48" y1="58" x2="72" y2="58" stroke="var(--color-border)" strokeWidth="3" strokeLinecap="round" />
                <line x1="48" y1="68" x2="60" y2="68" stroke="var(--color-border)" strokeWidth="3" strokeLinecap="round" />
              </svg>
            </div>
            <h3 className="font-display" style={{ fontSize: '1.375rem', marginBottom: 8 }}>{t('history.noPrescriptions')}</h3>
            <p style={{ marginBottom: 20, color: 'var(--color-text-muted)', fontSize: '0.9375rem' }}>
              {t('history.scanPrompt')}
            </p>
            <button className="btn btn-primary" onClick={() => navigate('/intake')}>
              {t('history.scanNow')}
            </button>
          </div>
        ) : (
          <div className="history-timeline">
            {groupedHistory.map((group, gi) => (
              <div key={gi} className="history-month-group">
                <div className="month-header">
                  <h3 className="month-title">{group.month}</h3>
                  {group.totalSaved > 0 && (
                    <span className="month-saved">{t('history.savedAmount', { amount: Math.round(group.totalSaved).toLocaleString('en-IN') })}</span>
                  )}
                </div>
                <div className="month-timeline">
                  {group.records.map((rec, j) => {
                    const hasGeneric = (rec.savings || 0) > 0;
                    const d = rec.date ? new Date(rec.date) : new Date(rec.timestamp || Date.now());
                    const dateStr = d.toLocaleDateString(localeStr, { day: 'numeric', month: 'short' });
                    return (
                      <div key={j} className="timeline-item">
                        <div className="timeline-dot-wrap">
                          <div className={`timeline-dot ${hasGeneric ? 'teal' : 'amber'}`} />
                          {j < group.records.length - 1 && <div className="timeline-line" />}
                        </div>
                        <div
                          className="timeline-card"
                          onClick={() => navigate('/card', { state: { prescriptionData: rec } })}
                          role="button"
                          tabIndex={0}
                          onKeyDown={e => e.key === 'Enter' && navigate('/card', { state: { prescriptionData: rec } })}
                        >
                          <div className="tl-card-header">
                            <span className="tl-date">{dateStr}</span>
                            <span className={`tl-badge ${hasGeneric ? 'tl-badge-teal' : 'tl-badge-amber'}`}>
                              {hasGeneric ? t('history.genericMatched') : t('history.noMatch')}
                            </span>
                          </div>
                          <div className="tl-symptoms">{rec.symptoms || t('history.generalCheckup')}</div>
                          <div className="tl-footer">
                            <span className="tl-meds">{t('history.medicinesCount', { count: (rec.medicines || []).length })}</span>
                            {hasGeneric && (
                              <span className="tl-saving">{t('history.savedAmount', { amount: Math.round(rec.savings).toLocaleString('en-IN') })}</span>
                            )}
                          </div>
                          <ChevronRight size={16} className="tl-chevron" />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
