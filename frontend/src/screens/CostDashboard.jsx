import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft } from 'lucide-react';
import { Chart } from 'chart.js/auto';
import gsap from 'gsap';
import { useAppState } from '../hooks/useAppState';
import './CostDashboard.css';
import { BarChart2 } from 'lucide-react';

export const CostDashboard = () => {
  const navigate = useNavigate();
  const { history } = useAppState();
  const [period, setPeriod] = useState('course'); // 'course', '30d', '3mo', '6mo'
  
  const chartRef = useRef(null);
  const chartInstance = useRef(null);
  const savingsNumRef = useRef(null);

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
    let branded = 0;
    let generic = 0;
    history.forEach(rec => {
      // Use stored prescription data to sum course costs
      (rec.medicines || []).forEach(m => {
        // Approximate single course cost if only unit prices are available,
        // but typically backend provides cost_projection
        if (m.brandedPrice) branded += (m.brandedPrice * (m.duration_days || 5));
        if (m.genericPrice) generic += (m.genericPrice * (m.duration_days || 5));
      });
    });
    // Fallbacks if history is sparse/missing
    if (branded === 0) branded = 1250.50;
    if (generic === 0) generic = 250.10;
    return { branded, generic, savings: branded - generic };
  }, [history]);

  // Project costs based on selected period
  const currentData = useMemo(() => {
    const multipliers = {
      'course': 1,
      '30d': 30 / 5, // Assuming average course is 5 days
      '3mo': 90 / 5,
      '6mo': 180 / 5
    };
    const m = multipliers[period];
    return {
      prescribed: historyTotals.branded * m,
      generic: historyTotals.generic * m,
      savings: historyTotals.savings * m
    };
  }, [historyTotals, period]);

  const prevSavingsRef = useRef(0);

  useEffect(() => {
    // Animate the savings number
    const obj = { val: prevSavingsRef.current };
    gsap.to(obj, {
      val: currentData.savings,
      duration: 1.2,
      ease: 'power3.out',
      onUpdate: () => {
        if (savingsNumRef.current) {
          savingsNumRef.current.innerText = `₹${Math.round(obj.val).toLocaleString('en-IN')}`;
        }
      }
    });
    prevSavingsRef.current = currentData.savings;
  }, [currentData.savings]);

  useEffect(() => {
    if (!chartRef.current) return;
    if (chartInstance.current) chartInstance.current.destroy();

    const getLabels = () => {
      if (period === 'course') return ['Start', 'Day 2', 'Day 3', 'Day 4', 'End'];
      if (period === '30d') return ['Week 1', 'Week 2', 'Week 3', 'Week 4'];
      if (period === '3mo') return ['Month 1', 'Month 2', 'Month 3'];
      return ['M1', 'M2', 'M3', 'M4', 'M5', 'M6'];
    };

    const labels = getLabels();
    const steps = labels.length;
    
    // Generate cumulative data points
    const genData = (maxVal) => {
      const stepVal = maxVal / (steps - 1);
      return Array.from({ length: steps }, (_, i) => i * stepVal);
    };

    const maxP = currentData.prescribed;
    const maxG = currentData.generic;

    chartInstance.current = new Chart(chartRef.current, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Branded Cost',
            data: genData(maxP),
            borderColor: '#f87171',
            backgroundColor: 'rgba(248, 113, 113, 0.1)',
            fill: true,
            tension: 0.4,
            pointRadius: 0,
            pointHoverRadius: 4
          },
          {
            label: 'Generic Cost',
            data: genData(maxG),
            borderColor: 'var(--color-primary)',
            backgroundColor: 'rgba(1, 105, 111, 0.1)',
            fill: true,
            tension: 0.4,
            pointRadius: 0,
            pointHoverRadius: 4
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { position: 'top', align: 'end', labels: { usePointStyle: true, boxWidth: 6, font: { family: 'Satoshi' } } },
          tooltip: {
            callbacks: { label: (ctx) => `${ctx.dataset.label}: ₹${Math.round(ctx.raw).toLocaleString('en-IN')}` }
          }
        },
        scales: {
          y: { beginAtZero: true, grid: { color: 'var(--color-border)' }, ticks: { callback: v => `₹${v}` } },
          x: { grid: { display: false } }
        },
        animation: { duration: 1200, easing: 'easeOutQuart' }
      }
    });

    return () => { if (chartInstance.current) chartInstance.current.destroy(); };
  }, [currentData, period]);

  return (
    <div className="cost-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate(-1)}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Cost Projection</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="cost-content fade-in-up">
        <div className="period-tabs">
          {['course', '30d', '3mo', '6mo'].map(p => (
            <button 
              key={p} 
              className={`period-tab ${period === p ? 'active' : ''}`}
              onClick={() => setPeriod(p)}
            >
              {p === 'course' ? 'Course' : p.toUpperCase()}
            </button>
          ))}
        </div>

        <div className="savings-hero-large">
          <span className="text-muted">You Could Save</span>
          <h1 className="font-display text-amber savings-number" ref={savingsNumRef}>₹0</h1>
          <span className="text-muted text-sm" style={{ textTransform: 'none' }}>if substituted with Jan Aushadhi generics</span>
        </div>

        <div className="kpi-row">
          <div className="kpi-card">
            <span className="kpi-label">Branded</span>
            <span className="kpi-val text-alert">₹{currentData.prescribed.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</span>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Generic</span>
            <span className="kpi-val text-primary">₹{currentData.generic.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</span>
          </div>
        </div>

        <div className="chart-container">
          <canvas ref={chartRef}></canvas>
        </div>
      </div>
    </div>
  );
};
