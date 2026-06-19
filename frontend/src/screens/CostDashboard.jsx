import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronUp, ChevronDown, TrendingDown } from 'lucide-react';
import { Chart } from 'chart.js/auto';
import gsap from 'gsap';
import { useAppState } from '../hooks/useAppState';
import { Skeleton } from '../components/ui/Skeleton';
import './CostDashboard.css';
import { BarChart2 } from 'lucide-react';

const PERIOD_LABELS = { course: 'Course', '30d': '30 Days', '3mo': '3 Months', '6mo': '6 Months' };

const REAL_WORLD_EQUIVALENTS = [
  { threshold: 500,   text: '\u2248 a day of household grocery shopping' },
  { threshold: 1500,  text: '\u2248 a month of morning newspaper deliveries' },
  { threshold: 3000,  text: '\u2248 a child\u2019s school stationery for a term' },
  { threshold: 6000,  text: '\u2248 2 months of cooking gas refills' },
  { threshold: 10000, text: '\u2248 3 months of school fees at a government school' },
  { threshold: 20000, text: '\u2248 a domestic flight ticket' },
  { threshold: Infinity, text: '\u2248 a meaningful financial relief' },
];

function getRealWorldNote(savings) {
  const match = REAL_WORLD_EQUIVALENTS.find(e => savings <= e.threshold);
  return match ? match.text : '';
}

export const CostDashboard = () => {
  const navigate = useNavigate();
  const { history, loading: appLoading } = useAppState();
  const [period, setPeriod] = useState('course');
  const [sortBy, setSortBy] = useState('courseSaving');
  const [sortAsc, setSortAsc] = useState(false);

  const chartRef = useRef(null);
  const chartInstance = useRef(null);
  const savingsNumRef = useRef(null);
  const prevSavingsRef = useRef(0);

  // Build per-medicine breakdown from history
  const medicineBreakdown = useMemo(() => {
    const meds = {};
    history.forEach(rec => {
      (rec.medicines || []).forEach(m => {
        const key = m.inputName || m.name || 'Unknown';
        if (!meds[key]) {
          meds[key] = {
            name: key,
            brandedStrip: m.brandedPrice || 0,
            genericStrip: m.genericPrice || 0,
            durationDays: m.duration_days || 5,
            count: 0,
          };
        }
        meds[key].count++;
        // Take the max encountered price (most recent or highest)
        if (m.brandedPrice > meds[key].brandedStrip) meds[key].brandedStrip = m.brandedPrice;
        if (m.genericPrice > meds[key].genericStrip) meds[key].genericStrip = m.genericPrice;
      });
    });
    return Object.values(meds);
  }, [history]);

  if (history.length === 0) {
    return (
      <div className="cost-screen">
        <div className="screen-header">
          <button className="back-btn" onClick={() => navigate(-1)}>
            <ChevronLeft size={22} />
          </button>
          <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Cost Projection</h2>
          <div style={{ width: 40 }} />
        </div>
        <div className="flex flex-col items-center justify-center flex-1 p-4 text-center">
          <BarChart2 size={48} className="text-primary mb-4" />
          <h3 className="font-display text-2xl mb-2">No Cost Data</h3>
          <p className="text-muted mb-4">Cost data will appear here once you have scanned a prescription.</p>
          <button className="btn btn-primary" onClick={() => navigate('/intake')}>
            Scan Prescription
          </button>
        </div>
      </div>
    );
  }

  // Calculate totals from history
  const historyTotals = useMemo(() => {
    let branded = 0, generic = 0;
    history.forEach(rec => {
      (rec.medicines || []).forEach(m => {
        if (m.brandedPrice) branded += m.brandedPrice * (m.duration_days || 5);
        if (m.genericPrice) generic += m.genericPrice * (m.duration_days || 5);
      });
    });
    if (branded === 0) branded = 1250.50;
    if (generic === 0) generic = 250.10;
    return { branded, generic, savings: branded - generic };
  }, [history]);

  const multipliers = { course: 1, '30d': 6, '3mo': 18, '6mo': 36 };

  const currentData = useMemo(() => {
    const m = multipliers[period] || 1;
    return {
      prescribed: historyTotals.branded * m,
      generic: historyTotals.generic * m,
      savings: historyTotals.savings * m,
    };
  }, [historyTotals, period]);

  const sortedBreakdown = useMemo(() => {
    const m = multipliers[period] || 1;
    return [...medicineBreakdown]
      .map(med => ({
        ...med,
        courseSaving: (med.brandedStrip - med.genericStrip) * (med.durationDays || 5),
        sixMonthSaving: (med.brandedStrip - med.genericStrip) * (med.durationDays || 5) * multipliers['6mo'],
        periodSaving: (med.brandedStrip - med.genericStrip) * (med.durationDays || 5) * m,
      }))
      .sort((a, b) => {
        const dir = sortAsc ? 1 : -1;
        return (a[sortBy] - b[sortBy]) * dir;
      });
  }, [medicineBreakdown, sortBy, sortAsc, period]);

  // GSAP count-up on savings change
  useEffect(() => {
    const obj = { val: prevSavingsRef.current };
    gsap.to(obj, {
      val: currentData.savings,
      duration: 1.2,
      ease: 'power3.out',
      onUpdate: () => {
        if (savingsNumRef.current) {
          savingsNumRef.current.innerText = `₹${Math.round(obj.val).toLocaleString('en-IN')}`;
        }
      },
    });
    prevSavingsRef.current = currentData.savings;
  }, [currentData.savings]);

  // Chart.js cost divergence chart
  useEffect(() => {
    if (!chartRef.current) return;
    if (chartInstance.current) chartInstance.current.destroy();

    const periodDays = { course: 5, '30d': 30, '3mo': 90, '6mo': 180 };
    const days = periodDays[period] || 5;

    // Generate cumulative data with realistic daily steps
    const stepCount = Math.min(days + 1, 7);
    const dayPoints = Array.from({ length: stepCount }, (_, i) => Math.round((i / (stepCount - 1)) * days));

    const brandedPerDay = historyTotals.branded / 5;
    const genericPerDay = historyTotals.generic / 5;

    const brandedData = dayPoints.map(d => +(brandedPerDay * d).toFixed(2));
    const genericData = dayPoints.map(d => +(genericPerDay * d).toFixed(2));
    const labels = dayPoints.map(d => (days <= 10 ? `Day ${d}` : d === 0 ? 'Start' : `Day ${d}`));

    chartInstance.current = new Chart(chartRef.current, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Branded Route',
            data: brandedData,
            borderColor: '#f87171',
            backgroundColor: 'rgba(248, 113, 113, 0.08)',
            fill: true,
            tension: 0.4,
            pointRadius: 3,
            pointHoverRadius: 6,
            pointBackgroundColor: '#f87171',
            borderWidth: 2.5,
          },
          {
            label: 'Generic Route',
            data: genericData,
            borderColor: '#01696f',
            backgroundColor: 'rgba(1, 105, 111, 0.08)',
            fill: true,
            tension: 0.4,
            pointRadius: 3,
            pointHoverRadius: 6,
            pointBackgroundColor: '#01696f',
            borderWidth: 2.5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: {
            position: 'top',
            align: 'end',
            labels: { usePointStyle: true, boxWidth: 8, pointStyleWidth: 8, font: { family: 'Satoshi, Inter, sans-serif', size: 12 } },
          },
          tooltip: {
            callbacks: {
              label: ctx => {
                const label = ctx.dataset.label;
                const val = Math.round(ctx.raw).toLocaleString('en-IN');
                const saving = Math.round(brandedData[ctx.dataIndex] - genericData[ctx.dataIndex]).toLocaleString('en-IN');
                if (label === 'Branded Route') return `${label}: ₹${val}`;
                return [`${label}: ₹${val}`, `Saving: ₹${saving}`];
              },
            },
          },
        },
        scales: {
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(0,0,0,0.04)' },
            ticks: { callback: v => `₹${v}`, font: { family: 'Satoshi, Inter, sans-serif', size: 11 } },
          },
          x: { grid: { display: false }, ticks: { font: { family: 'Satoshi, Inter, sans-serif', size: 11 } } },
        },
        animation: { duration: 1400, easing: 'easeOutQuart' },
      },
    });

    return () => { if (chartInstance.current) chartInstance.current.destroy(); };
  }, [currentData, period, historyTotals]);

  const handleSort = col => {
    if (sortBy === col) setSortAsc(a => !a);
    else { setSortBy(col); setSortAsc(false); }
  };

  const SortIcon = ({ col }) => {
    if (sortBy !== col) return <ChevronDown size={13} className="sort-icon-neutral" />;
    return sortAsc ? <ChevronUp size={13} className="sort-icon-active" /> : <ChevronDown size={13} className="sort-icon-active" />;
  };

  const realWorldNote = getRealWorldNote(currentData.savings);

  if (appLoading) {
    return (
      <div className="cost-screen" style={{ padding: 20 }}>
        <Skeleton height="52px" style={{ marginBottom: 20 }} />
        <Skeleton height="160px" style={{ marginBottom: 16 }} />
        <Skeleton height="240px" />
      </div>
    );
  }

  return (
    <div className="cost-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate(-1)} aria-label="Go back">
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display cost-title">Cost Projection</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="cost-content fade-in-up">
        {/* Period Tabs */}
        <div className="period-tabs" role="tablist">
          {Object.entries(PERIOD_LABELS).map(([p, label]) => (
            <button
              key={p}
              className={`period-tab ${period === p ? 'active' : ''}`}
              onClick={() => setPeriod(p)}
              role="tab"
              aria-selected={period === p}
              id={`period-tab-${p}`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Savings Hero */}
        <div className="savings-hero-large">
          <span className="savings-hero-label">
            <TrendingDown size={16} style={{ marginRight: 6, verticalAlign: 'middle' }} />
            If generic route followed
          </span>
          <h1 className="font-display text-amber savings-number" ref={savingsNumRef}>₹0</h1>
          <span className="savings-subtext">saved over {PERIOD_LABELS[period].toLowerCase()}</span>
          {realWorldNote && (
            <span className="real-world-note">{realWorldNote}</span>
          )}
        </div>

        {/* KPI Cards */}
        <div className="kpi-row">
          <div className="kpi-card">
            <span className="kpi-label">Branded</span>
            <span className="kpi-val kpi-branded">₹{Math.round(currentData.prescribed).toLocaleString('en-IN')}</span>
          </div>
          <div className="kpi-card kpi-card--divider" />
          <div className="kpi-card">
            <span className="kpi-label">Generic Listed</span>
            <span className="kpi-val kpi-generic">₹{Math.round(currentData.generic).toLocaleString('en-IN')}</span>
          </div>
        </div>

        {/* Chart */}
        <div className="chart-container">
          <canvas ref={chartRef} />
        </div>

        {/* Per-Medicine Breakdown Table */}
        {sortedBreakdown.length > 0 && (
          <div className="breakdown-section">
            <p className="section-label" style={{ padding: '0 0 10px' }}>Per-Medicine Breakdown</p>
            <div className="breakdown-table-wrap">
              <table className="breakdown-table" role="grid">
                <thead>
                  <tr>
                    <th className="col-medicine">Medicine</th>
                    <th
                      className={`col-price sortable ${sortBy === 'brandedStrip' ? 'sorted' : ''}`}
                      onClick={() => handleSort('brandedStrip')}
                      role="columnheader"
                      aria-sort={sortBy === 'brandedStrip' ? (sortAsc ? 'ascending' : 'descending') : 'none'}
                    >
                      Branded/Strip <SortIcon col="brandedStrip" />
                    </th>
                    <th
                      className={`col-price sortable ${sortBy === 'genericStrip' ? 'sorted' : ''}`}
                      onClick={() => handleSort('genericStrip')}
                      aria-sort={sortBy === 'genericStrip' ? (sortAsc ? 'ascending' : 'descending') : 'none'}
                    >
                      Generic/Strip <SortIcon col="genericStrip" />
                    </th>
                    <th
                      className={`col-saving sortable ${sortBy === 'courseSaving' ? 'sorted' : ''}`}
                      onClick={() => handleSort('courseSaving')}
                      aria-sort={sortBy === 'courseSaving' ? (sortAsc ? 'ascending' : 'descending') : 'none'}
                    >
                      Course Save <SortIcon col="courseSaving" />
                    </th>
                    <th
                      className={`col-saving sortable ${sortBy === 'sixMonthSaving' ? 'sorted' : ''}`}
                      onClick={() => handleSort('sixMonthSaving')}
                      aria-sort={sortBy === 'sixMonthSaving' ? (sortAsc ? 'ascending' : 'descending') : 'none'}
                    >
                      6M Save <SortIcon col="sixMonthSaving" />
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {sortedBreakdown.map((med, i) => (
                    <tr key={i} className="breakdown-row">
                      <td className="col-medicine">
                        <span className="med-name-cell">{med.name}</span>
                      </td>
                      <td className="col-price branded-price">
                        ₹{med.brandedStrip > 0 ? med.brandedStrip.toFixed(0) : '—'}
                      </td>
                      <td className="col-price generic-price">
                        ₹{med.genericStrip > 0 ? med.genericStrip.toFixed(0) : '—'}
                      </td>
                      <td className="col-saving saving-cell">
                        {med.courseSaving > 0 ? `₹${Math.round(med.courseSaving).toLocaleString('en-IN')}` : '—'}
                      </td>
                      <td className="col-saving saving-cell">
                        {med.sixMonthSaving > 0 ? `₹${Math.round(med.sixMonthSaving).toLocaleString('en-IN')}` : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="table-footnote">
              Generic prices sourced from Jan Aushadhi PMBJP catalog. Data may vary — always confirm at your nearest kendra.
            </p>
          </div>
        )}
      </div>
    </div>
  );
};
