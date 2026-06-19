import React, { useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { Chart } from 'chart.js/auto';
import { ChevronRight, CheckCircle, XCircle, ScanLine, Pill } from 'lucide-react';
import { useAppState } from '../hooks/useAppState';
import { useTranslation } from '../lib/i18n';
import './HomeDashboard.css';

function getTimeGreeting(lang) {
  const hour = new Date().getHours();
  const greetings = {
    en: hour < 12 ? 'Good morning,' : hour < 17 ? 'Good afternoon,' : 'Good evening,',
    hi: hour < 12 ? 'सुप्रभात,' : hour < 17 ? 'नमस्कार,' : 'शुभ संध्या,',
    mr: hour < 12 ? 'शुभ प्रभात,' : hour < 17 ? 'नमस्कार,' : 'शुभ संध्याकाळ,',
  };
  return greetings[lang] || greetings.en;
}

export const HomeDashboard = () => {
  const navigate = useNavigate();
  const { t, lang, setLang } = useTranslation();
  const { history, schedule, profile } = useAppState();
  const chartRef = useRef(null);
  const chartInstance = useRef(null);

  const activePrescriptions = useMemo(() => {
    const today = new Date().toISOString().split('T')[0];
    const ids = new Set(
      schedule
        .filter(s => s.end_date >= today)
        .map(s => s.prescriptionId || 'default')
    );
    return ids.size;
  }, [schedule]);

  const lifetimeSavings = useMemo(() => {
    return history.reduce((acc, h) => acc + (h.savings || 0), 0);
  }, [history]);

  const nextDose = useMemo(() => {
    const now = new Date();
    const hour = now.getHours();
    const timeMap = { morning: 9, afternoon: 13, evening: 20, bedtime: 22, night: 22, as_needed: 99 };
    const today = now.toISOString().split('T')[0];
    const todayDoses = schedule.filter(s => s.start_date <= today && s.end_date >= today);
    const sortedByTime = [...todayDoses].sort((a, b) =>
      (timeMap[a.time_of_day] || 0) - (timeMap[b.time_of_day] || 0)
    );
    // find next dose after current hour
    const upcoming = sortedByTime.find(d => (timeMap[d.time_of_day] || 0) > hour);
    return upcoming || sortedByTime[0] || null;
  }, [schedule]);

  const timeLabels = { morning: '9:00 AM', afternoon: '1:00 PM', evening: '8:00 PM', bedtime: '10:00 PM', night: '10:00 PM', as_needed: 'As Needed' };

  const recentPrescriptions = history.slice(0, 3);

  useEffect(() => {
    if (!chartRef.current) return;
    if (chartInstance.current) chartInstance.current.destroy();
    const savings = history.length > 0
      ? history.slice(0, 4).reverse().map(h => h.savings || 0)
      : [0, 100, 300, lifetimeSavings || 500];
    const labels = savings.map((_, i) => `W${i + 1}`);
    chartInstance.current = new Chart(chartRef.current, {
      type: 'line',
      data: {
        labels,
        datasets: [{
          data: savings,
          borderColor: 'var(--color-primary)',
          backgroundColor: 'rgba(1, 105, 111, 0.12)',
          borderWidth: 2.5,
          tension: 0.45,
          fill: true,
          pointRadius: 0,
          pointHoverRadius: 4,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false }, tooltip: { enabled: false } },
        scales: { x: { display: false }, y: { display: false } },
        animation: { duration: 1200, easing: 'easeOutQuart' }
      }
    });
    return () => { if (chartInstance.current) chartInstance.current.destroy(); };
  }, [history, lifetimeSavings]);

  const userName = profile?.basicInfo?.name?.split(' ')[0] || '';

  return (
    <div className="home-dashboard">
      <header className="home-header">
        <div>
          <h1 className="home-greeting font-display">
            {getTimeGreeting(lang)}{userName ? ` ${userName}` : ''}
          </h1>
          <p className="home-subtitle">
            {activePrescriptions > 0
              ? `${activePrescriptions} active prescription${activePrescriptions > 1 ? 's' : ''}`
              : 'No active prescriptions'}
          </p>
        </div>
        <div className="header-actions">
          <select
            className="lang-select"
            value={lang}
            onChange={e => setLang(e.target.value)}
            aria-label="Language"
          >
            <option value="en">Eng</option>
            <option value="hi">हिंदी</option>
            <option value="mr">मराठी</option>
          </select>
          <div
            className="profile-avatar"
            onClick={() => navigate('/profile')}
            title="Health Profile"
          >
            {userName ? userName[0].toUpperCase() : 'P'}
          </div>
        </div>
      </header>

      <div className="dashboard-scroll">
        {/* SCAN CTA */}
        <div
          className="scan-cta-card fade-in-up"
          onClick={() => navigate('/intake')}
          role="button"
          tabIndex={0}
          onKeyDown={e => e.key === 'Enter' && navigate('/intake')}
        >
          <div className="scan-cta-icon">
            <ScanLine size={24} color="#fff" />
          </div>
          <div className="scan-cta-text">
            <h3>Scan Prescription</h3>
            <p>Upload or photograph your prescription</p>
          </div>
          <ChevronRight size={20} className="scan-cta-arrow" />
        </div>

        {/* NEXT DOSE */}
        <section className="fade-in-up fade-in-up-delay-1">
          <p className="section-label">Next Dose</p>
          {nextDose ? (
            <div className="dose-card">
              <div className="dose-card-header">
                <span className="dose-time-badge">
                  {timeLabels[nextDose.time_of_day] || nextDose.time_of_day}
                </span>
                <span className="dose-meal-tag">
                  {nextDose.food_instruction || 'After meal'}
                </span>
              </div>
              <div className="dose-meds-list">
                <div className="dose-med-item">
                  <span className="dose-med-dot"></span>
                  <span>{nextDose.medicine_name} {nextDose.dosage}</span>
                </div>
              </div>
              <div className="dose-actions">
                <button className="btn btn-ghost btn-sm">
                  <XCircle size={15} /> Skip
                </button>
                <button className="btn btn-primary btn-sm" onClick={() => navigate('/schedule')}>
                  <CheckCircle size={15} /> Taken
                </button>
              </div>
            </div>
          ) : (
            <div className="dose-empty" style={{background: 'var(--color-surface)', borderRadius: 'var(--radius-card)', border: '1px solid var(--color-border)', padding: 24}}>
              <Pill size={36} color="var(--color-text-light)" style={{margin: '0 auto 12px'}} />
              <p style={{marginBottom: 12, fontSize: '0.9375rem'}}>No upcoming doses scheduled</p>
              <button className="btn btn-secondary btn-sm" onClick={() => navigate('/intake')}>
                Add Prescription
              </button>
            </div>
          )}
        </section>

        {/* SAVINGS */}
        <section className="fade-in-up fade-in-up-delay-2">
          <p className="section-label">Your Savings</p>
          <div className="savings-card" onClick={() => navigate('/cost')} role="button" tabIndex={0}>
            <div className="savings-info">
              <p className="savings-label">This month</p>
              <div className="savings-amount">
                ₹{lifetimeSavings.toLocaleString('en-IN')}
              </div>
            </div>
            <div className="savings-chart-wrap">
              <canvas ref={chartRef}></canvas>
            </div>
          </div>
        </section>

        {/* RECENT PRESCRIPTIONS */}
        <section className="fade-in-up fade-in-up-delay-3">
          <p className="section-label">Recent Prescriptions</p>
          {recentPrescriptions.length > 0 ? (
            <div className="recent-list">
              {recentPrescriptions.map((rec, i) => (
                <div
                  key={i}
                  className="recent-card"
                  onClick={() => navigate('/card', { state: { prescriptionData: rec } })}
                  role="button"
                  tabIndex={0}
                >
                  <span className={`recent-dot ${rec.savings > 0 ? 'recent-dot-teal' : 'recent-dot-amber'}`}></span>
                  <div className="recent-info">
                    <div className="recent-date">
                      {rec.date ? new Date(rec.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : 'Unknown date'}
                    </div>
                    <div className="recent-symptoms">{rec.symptoms || 'General checkup'}</div>
                    <div className="recent-meds">{rec.medicines?.length || 0} medicines · {rec.savings > 0 ? `Saved ₹${rec.savings}` : 'No generic found'}</div>
                  </div>
                  <ChevronRight size={18} color="var(--color-text-light)" />
                </div>
              ))}
            </div>
          ) : (
            <div className="recent-empty">
              <p>No prescriptions scanned yet.</p>
              <button className="btn btn-secondary btn-sm" onClick={() => navigate('/intake')}>
                Start Scanning
              </button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
