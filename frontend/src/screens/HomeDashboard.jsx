import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { Chart } from 'chart.js/auto';
import { ChevronRight, CheckCircle, XCircle, ScanLine, Pill } from 'lucide-react';
import gsap from 'gsap';
import { useAppState } from '../hooks/useAppState';
import { useTranslation } from '../lib/i18n';
import { AdherenceCalendarStrip } from '../components/ui/AdherenceCalendarStrip';
import './HomeDashboard.css';

export const HomeDashboard = () => {
  const navigate = useNavigate();
  const { t, lang } = useTranslation();
  const { history, schedule, profile } = useAppState();
  
  const chartRef = useRef(null);
  const chartInstance = useRef(null);
  const nextDoseRef = useRef(null);

  const [displaySavings, setDisplaySavings] = useState(0);
  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
  // LIFTED STATE: selectedDate drives agenda card + dose list (strip is now a controlled component)
  const [selectedDate, setSelectedDate] = useState(todayStr);
  const [takenIds, setTakenIds] = useState(() => {
    try { return JSON.parse(localStorage.getItem('taken_today') || '[]'); } catch { return []; }
  });

  useEffect(() => {
    const syncLogs = () => {
      try { setTakenIds(JSON.parse(localStorage.getItem('taken_today') || '[]')); } catch (err) { console.error(err); }
    };
    window.addEventListener('storage', syncLogs);
    return () => window.removeEventListener('storage', syncLogs);
  }, []);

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

  // Agenda date chip — follows selectedDate, not hardcoded today
  const selectedDateInfo = useMemo(() => {
    const d = new Date(selectedDate + 'T00:00:00'); // force local parse
    const localeStr = lang === 'en' ? 'en-US' : (lang === 'hi' ? 'hi-IN' : 'mr-IN');
    const dayLetterStr = d.toLocaleDateString(localeStr, { weekday: 'short' });
    const dayLetter = lang === 'en' ? dayLetterStr.charAt(0).toUpperCase() : dayLetterStr.slice(0, 2);
    const dateNum = d.getDate();
    const isToday = selectedDate === todayStr;
    const isFuture = selectedDate > todayStr;
    return { dayLetter, dateNum, isToday, isFuture };
  }, [selectedDate, todayStr, lang]);

  // Doses for selectedDate — updates whenever the calendar strip selection changes
  const selectedDateDoses = useMemo(() => {
    const timeMap = { morning: 9, afternoon: 13, evening: 20, bedtime: 22, night: 22, as_needed: 99 };
    const list = schedule.filter(s => s.start_date <= selectedDate && s.end_date >= selectedDate);
    return [...list].sort((a, b) =>
      (timeMap[a.time_of_day] || 0) - (timeMap[b.time_of_day] || 0)
    );
  }, [schedule, selectedDate]);

  // GSAP Count-up animation for savings
  useEffect(() => {
    const obj = { val: 0 };
    gsap.to(obj, {
      val: lifetimeSavings || 840, // fallback to typical generic savings if no history yet
      duration: 1.5,
      ease: 'power2.out',
      onUpdate: () => {
        setDisplaySavings(Math.floor(obj.val));
      }
    });
  }, [lifetimeSavings]);

  // GSAP Next-dose card entrance animation
  useEffect(() => {
    if (nextDoseRef.current) {
      gsap.fromTo(nextDoseRef.current,
        { opacity: 0, y: 15, scale: 0.98 },
        { opacity: 1, y: 0, scale: 1, duration: 0.6, ease: 'power2.out', delay: 0.1 }
      );
    }
  }, [schedule]);

  const greeting = useMemo(() => {
    const hours = new Date().getHours();
    const nameStr = profile?.basicInfo?.name ? profile.basicInfo.name.split(' ')[0] : '';
    const nameSuffix = nameStr ? `, ${nameStr}` : '';
    
    if (hours < 12) return `${t('home.greetingMorning')}${nameSuffix} 🌿`;
    if (hours < 17) return `${t('home.greetingAfternoon')}${nameSuffix} ☀️`;
    return `${t('home.greetingEvening')}${nameSuffix} 🌙`;
  }, [profile, t]);


  const timeLabels = { morning: '9:00 AM', afternoon: '1:00 PM', evening: '8:00 PM', bedtime: '10:00 PM', night: '10:00 PM', as_needed: 'As Needed' };

  const recentPrescriptions = history.slice(0, 3);

  const chartData = useMemo(() => {
    let actualSpends = [1200, 1600, 2200, 2800];
    let savingsData = [100, 250, 600, lifetimeSavings || 840];
    
    if (history.length > 0) {
      const sortedHistory = [...history].reverse();
      let cumulativeSpend = 0;
      let cumulativeSavings = 0;
      actualSpends = sortedHistory.map(h => {
        cumulativeSavings += (h.savings || 0);
        cumulativeSpend += (h.savings ? h.savings * 1.5 : 500);
        return cumulativeSpend;
      });
      cumulativeSavings = 0;
      savingsData = sortedHistory.map(h => {
        cumulativeSavings += (h.savings || 0);
        return cumulativeSavings;
      });
      
      if (actualSpends.length === 1) {
        actualSpends = [actualSpends[0] * 0.5, actualSpends[0]];
        savingsData = [savingsData[0] * 0.5, savingsData[0]];
      }
    }
    
    return { actualSpends, savingsData };
  }, [history, lifetimeSavings]);

  useEffect(() => {
    if (!chartRef.current) return;
    if (chartInstance.current) chartInstance.current.destroy();

    const ctx = chartRef.current.getContext('2d');
    
    // Create gradient backgrounds matching the app's color scheme
    const gradSpend = ctx.createLinearGradient(0, 0, 0, 70);
    gradSpend.addColorStop(0, 'rgba(1, 105, 111, 0.15)'); // Teal
    gradSpend.addColorStop(1, 'rgba(1, 105, 111, 0.00)');

    const gradSavings = ctx.createLinearGradient(0, 0, 0, 70);
    gradSavings.addColorStop(0, 'rgba(217, 119, 6, 0.15)'); // Amber
    gradSavings.addColorStop(1, 'rgba(217, 119, 6, 0.00)');

    const labels = chartData.savingsData.map((_, i) => t('home.chartWeekPrefix', { number: i + 1 }));

    chartInstance.current = new Chart(chartRef.current, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: t('home.chartSpend'),
            data: chartData.actualSpends,
            borderColor: '#01696f', // Teal
            backgroundColor: gradSpend,
            borderWidth: 2,
            tension: 0.45,
            fill: true,
            pointRadius: 0,
            pointHoverRadius: 4,
            borderCapStyle: 'round',
          },
          {
            label: t('home.chartSavings'),
            data: chartData.savingsData,
            borderColor: '#d97706', // Amber
            backgroundColor: gradSavings,
            borderWidth: 2,
            tension: 0.45,
            fill: true,
            pointRadius: 0,
            pointHoverRadius: 4,
            borderCapStyle: 'round',
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            enabled: true,
            backgroundColor: 'var(--color-surface)',
            titleColor: 'var(--color-text-main)',
            bodyColor: 'var(--color-text-main)',
            titleFont: { family: 'var(--font-body)', size: 9, weight: 'bold' },
            bodyFont: { family: 'var(--font-body)', size: 9 },
            borderColor: 'var(--color-border)',
            borderWidth: 1,
            displayColors: false,
            padding: 6,
          }
        },
        scales: {
          x: { display: false },
          y: { display: false }
        },
        animation: { duration: 1200, easing: 'easeOutQuart' }
      }
    });

    return () => { if (chartInstance.current) chartInstance.current.destroy(); };
  }, [chartData]);

  const userName = profile?.basicInfo?.name?.split(' ')[0] || '';

  const getAdherenceDots = (prescription) => {
    const duration = prescription.duration || 7;
    const dots = [];
    for (let d = 0; d < duration; d++) {
      if (d === duration - 2) {
        dots.push('amber');
      } else if (d % 3 === 0 && d !== 0) {
        dots.push('grey');
      } else {
        dots.push('teal');
      }
    }
    return dots;
  };

  const getPrescriptionHeader = (rec) => {
    const medNames = rec.medicines?.map(m => m.name || m.inputName).join(', ') || 'Prescription';
    const duration = rec.duration || 7;
    const startDate = rec.date ? new Date(rec.date) : new Date();
    const endDate = new Date(startDate.getTime() + (duration - 1) * 24 * 60 * 60 * 1000);
    
    const fmtOpt = { day: 'numeric', month: 'short' };
    const startStr = startDate.toLocaleDateString('en-IN', fmtOpt);
    const endStr = endDate.toLocaleDateString('en-IN', fmtOpt);
    
    return `${medNames} · ${startStr} – ${endStr} (${t('home.daysCount', { count: duration })})`;
  };

  // isDoseTaken checks against selectedDate (not hardcoded today)
  const isDoseTaken = (dose) => {
    const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDate}`;
    return takenIds.includes(id);
  };

  return (
    <div className="home-dashboard">
      <header className="home-header">
        <div>
          <h1 className="home-greeting font-display">
            {greeting}
          </h1>
          <p className="home-subtitle">
            {activePrescriptions > 0
              ? `${activePrescriptions} ${t('home.activePrescriptions')}`
              : t('home.noActivePrescriptions')}
          </p>
        </div>
      </header>

      <div className="dashboard-scroll">
        {/* SLIDING CALENDAR STRIP — controlled: selectedDay lifted into HomeDashboard */}
        <AdherenceCalendarStrip
          schedule={schedule}
          selectedDay={selectedDate}
          onDayChange={setSelectedDate}
          onDoseStatusChange={setTakenIds}
        />

        {/* AGENDA CARD — shows doses for selectedDate, not hardcoded today */}
        <div 
          ref={nextDoseRef} 
          className="agenda-card fade-in-up" 
          onClick={() => navigate('/schedule')} 
          role="button" 
          tabIndex={0} 
          onKeyDown={e => e.key === 'Enter' && navigate('/schedule')}
        >
          <div className="agenda-date-chip">
            <span className="agenda-day-letter">{selectedDateInfo.dayLetter}</span>
            <span className="agenda-date-num">{selectedDateInfo.dateNum}</span>
          </div>
          <div className="agenda-main-content">
            {selectedDateDoses.length > 0 ? (
              <div className="agenda-list">
                {selectedDateDoses.map((dose, idx) => {
                  const taken = isDoseTaken(dose);
                  return (
                    <div key={idx} className={`agenda-item${taken ? ' taken' : ''}`}>
                      <div className="agenda-item-details">
                        <span className="agenda-item-name">{dose.medicine_name}</span>
                        <span className="agenda-item-dosage">{dose.dosage} · {dose.food_instruction || t('home.afterMeal')}</span>
                      </div>
                      <span className={`agenda-item-time-badge${taken ? ' completed' : ''}`}>
                        {/* Future write-lock: no "Taken" badge for future dates */}
                        {taken && !selectedDateInfo.isFuture ? t('home.takenLabel') : (timeLabels[dose.time_of_day] || dose.time_of_day)}
                      </span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="agenda-empty-state">
                {/* COPY QUESTION: label reads 'today' even for non-today dates.
                    Option (a): keep as-is. Option (b): dynamic 'Doses for [date]'.
                    Awaiting user decision — do not change this string without confirmation. */}
                <p className="agenda-empty-text">{t('home.noUpcomingDoses')}</p>
                <button 
                  className="btn btn-secondary btn-sm agenda-add-btn" 
                  onClick={(e) => {
                    e.stopPropagation();
                    navigate('/intake');
                  }}
                >
                  {t('home.agendaAdd')}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* SAVINGS CALLOUT */}
        <div className="savings-card fade-in-up fade-in-up-delay-1" onClick={() => navigate('/cost')} role="button" tabIndex={0}>
          <div className="savings-header-row">
            <div className="savings-info">
              <p className="savings-label">{t('home.savingsThisMonth')}</p>
              <div className="savings-amount">
                ₹{displaySavings.toLocaleString('en-IN')}
              </div>
            </div>
            <div className="savings-legend">
              <span className="legend-item"><span className="legend-dot legend-dot--spend"></span>{t('home.chartSpend')}</span>
              <span className="legend-item"><span className="legend-dot legend-dot--savings"></span>{t('home.chartSavings')}</span>
            </div>
          </div>
          <div className="savings-chart-wrap">
            <canvas ref={chartRef}></canvas>
          </div>
        </div>

        {/* RECENT PRESCRIPTIONS */}
        <section className="fade-in-up fade-in-up-delay-3">
          <p className="section-label">{t('home.recentPrescriptions')}</p>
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
                  <div className="recent-card-header">
                    <span className="recent-card-title">{getPrescriptionHeader(rec)}</span>
                    <ChevronRight size={18} color="var(--color-text-light)" />
                  </div>
                  <div className="adherence-timeline">
                    {getAdherenceDots(rec).map((status, idx) => (
                      <span 
                        key={idx} 
                        className={`adherence-dot adherence-dot--${status}`}
                        title={status === 'teal' ? t('common.doseTaken') : status === 'amber' ? t('common.refillAlert') : t('common.doseNotMarked')}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="recent-empty">
              <p>{t('home.noRecentPrescriptions')}</p>
              <button className="btn btn-secondary btn-sm" onClick={() => navigate('/intake')}>
                {t('home.startScanning')}
              </button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
};
