import { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronRight, Bell, Clock, Check, FileText } from 'lucide-react';
import gsap from 'gsap';
import { useAppState } from '../hooks/useAppState';
import { useTranslation } from '../lib/i18n';
import { AdherenceCalendarStrip } from '../components/ui/AdherenceCalendarStrip';
import './HomeDashboard.css';

export const HomeDashboard = () => {
  const navigate = useNavigate();
  const { t, lang } = useTranslation();
  const { history, schedule, profile } = useAppState();
  
  const nextDoseRef = useRef(null);

  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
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

  // Doses for selectedDate
  const selectedDateDoses = useMemo(() => {
    const timeMap = { morning: 9, afternoon: 13, evening: 20, bedtime: 22, night: 22, as_needed: 99 };
    const list = schedule.filter(s => s.start_date <= selectedDate && s.end_date >= selectedDate);
    return [...list].sort((a, b) =>
      (timeMap[a.time_of_day] || 0) - (timeMap[b.time_of_day] || 0)
    );
  }, [schedule, selectedDate]);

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

  const recentPrescriptions = useMemo(() => {
    return history.slice(0, 2);
  }, [history]);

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

  const isFutureDose = (dose, dateStr) => {
    if (dateStr > todayStr) return true;
    if (dateStr < todayStr) return false;
    const slot = dose.time_of_day || 'morning';
    const SLOT_HOURS = {
      morning: 9,
      afternoon: 13,
      evening: 20,
      bedtime: 22,
      night: 22,
      as_needed: 0,
    };
    const scheduledHour = SLOT_HOURS[slot] || 0;
    const now = new Date();
    const currentHour = now.getHours();
    return currentHour < scheduledHour;
  };

  const handleToggleDose = (dose) => {
    const isLocked = isFutureDose(dose, selectedDate) || selectedDate < todayStr;
    if (isLocked) return;

    const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDate}`;
    let newTaken = [...takenIds];
    if (takenIds.includes(id)) {
      newTaken = newTaken.filter(x => x !== id);
    } else {
      newTaken.push(id);
      if (navigator.vibrate) {
        navigator.vibrate(50);
      }
    }
    setTakenIds(newTaken);
    localStorage.setItem('taken_today', JSON.stringify(newTaken));
  };

  const allDosesTaken = useMemo(() => {
    if (selectedDateDoses.length === 0) return false;
    return selectedDateDoses.every(dose => {
      const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDate}`;
      return takenIds.includes(id);
    });
  }, [selectedDateDoses, takenIds, selectedDate]);

  const dosesCardTitle = useMemo(() => {
    if (selectedDate === todayStr) {
      return "Today's Medicines";
    }
    const d = new Date(selectedDate + 'T00:00:00');
    const localeStr = lang === 'en' ? 'en-US' : (lang === 'hi' ? 'hi-IN' : 'mr-IN');
    return `Medicines for ${d.toLocaleDateString(localeStr, { weekday: 'long', day: 'numeric', month: 'short' })}`;
  }, [selectedDate, todayStr, lang]);

  const todayDoses = useMemo(() => {
    return schedule.filter(s => s.start_date <= todayStr && s.end_date >= todayStr);
  }, [schedule, todayStr]);

  const todayTakenCount = useMemo(() => {
    return todayDoses.filter(dose => {
      const id = `${dose.medicine_name}-${dose.time_of_day}-${todayStr}`;
      return takenIds.includes(id);
    }).length;
  }, [todayDoses, takenIds, todayStr]);

  const renderDayStatus = () => {
    if (todayDoses.length === 0) {
      return (
        <p className="home-subtitle status-empty">
          No medicines scheduled today
        </p>
      );
    }

    if (todayTakenCount === todayDoses.length) {
      return (
        <p className="home-subtitle status-all-done">
          All done for today ✓
        </p>
      );
    }

    const remaining = todayDoses.length - todayTakenCount;
    return (
      <p className="home-subtitle status-pending">
        You have {remaining} {remaining === 1 ? 'dose' : 'doses'} due today
      </p>
    );
  };

  // Section 2: Refill alert banner logic
  const refillAlertMed = useMemo(() => {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const threeDaysLater = new Date(today.getTime() + 3 * 24 * 60 * 60 * 1000);
    
    for (const item of schedule) {
      if (!item.end_date) continue;
      const endDate = new Date(item.end_date + 'T00:00:00');
      if (endDate >= today && endDate <= threeDaysLater) {
        const diffTime = endDate.getTime() - today.getTime();
        const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
        if (diffDays >= 0 && diffDays <= 3) {
          return {
            name: item.medicine_name,
            days: diffDays
          };
        }
      }
    }
    return null;
  }, [schedule]);

  return (
    <div className="home-dashboard">
      <header className="home-header">
        <div>
          <h1 className="home-greeting font-display">
            {greeting}
          </h1>
          {renderDayStatus()}
        </div>
      </header>

      <div className="dashboard-scroll">
        {/* Section 2: Refill alert banner */}
        {refillAlertMed && (
          <div 
            className="refill-banner-card"
            onClick={() => navigate('/kendra')}
            role="button"
            tabIndex={0}
            onKeyDown={e => e.key === 'Enter' && navigate('/kendra')}
          >
            <Bell size={18} className="refill-banner-icon" />
            <span className="refill-banner-text">
              Your {refillAlertMed.name} course ends in {refillAlertMed.days} {refillAlertMed.days === 1 ? 'day' : 'days'} — tap to find a nearby Jan Aushadhi Kendra
            </span>
            <ChevronRight size={18} className="refill-banner-chevron" />
          </div>
        )}

        {/* Section 3: Today's doses card */}
        <div className="home-section-container">
          <p className="home-section-label">TODAY'S MEDICINES</p>
          <div ref={nextDoseRef} className="today-medicines-card">
            {selectedDateDoses.length === 0 ? (
              <div className="doses-empty-state">
                <p className="doses-empty-title">No medicines scheduled today</p>
                <span className="doses-empty-link" onClick={() => navigate('/intake')}>
                  Scan a prescription to get started
                </span>
              </div>
            ) : allDosesTaken ? (
              <div className="doses-celebration text-center">
                All medicines taken for today ✓
              </div>
            ) : (
              <>
                <div className="today-medicines-header">
                  <h3 className="today-medicines-title font-semibold">{dosesCardTitle}</h3>
                  <p className="today-medicines-subtitle text-sm">Tap Taken when you have taken each dose</p>
                </div>
                <div className="home-doses-list">
                  {selectedDateDoses.map((dose, idx) => {
                    const taken = isDoseTaken(dose);
                    const locked = isFutureDose(dose, selectedDate) || selectedDate < todayStr;
                    const future = isFutureDose(dose, selectedDate);
                    const displayTime = timeLabels[dose.time_of_day] || '9:00 AM';

                    return (
                      <div 
                        key={idx} 
                        className={`home-dose-row ${locked ? 'is-locked' : ''} ${taken ? 'is-taken' : ''}`}
                      >
                        <div className="home-dose-left">
                          <Clock size={16} className="home-dose-clock-icon" />
                          <span className="home-dose-time-text">{displayTime}</span>
                        </div>
                        <div className="home-dose-info">
                          <span className="home-dose-name font-semibold">{dose.medicine_name}</span>
                          <span className="home-dose-sub text-muted">
                            {dose.dosage} · {dose.food_instruction || t('home.afterMeal')}
                          </span>
                        </div>
                        <div className="home-dose-action">
                          {future ? (
                            <span className="home-dose-due-text">Due at {displayTime}</span>
                          ) : (
                            <button 
                              className={`home-taken-btn ${taken ? 'is-filled' : 'is-outlined'}`}
                              onClick={() => !locked && handleToggleDose(dose)}
                              disabled={locked && !taken}
                            >
                              {taken ? (
                                <>
                                  <Check size={14} strokeWidth={3} />
                                  <span>Taken</span>
                                </>
                              ) : (
                                <span>Taken</span>
                              )}
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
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

        {/* Section 4: Calendar strip */}
        <div className="home-section-container">
          <p className="home-section-label">BROWSE BY DATE</p>
          <AdherenceCalendarStrip
            schedule={schedule}
            selectedDay={selectedDate}
            onDayChange={setSelectedDate}
            onDoseStatusChange={setTakenIds}
            compact={true}
          />
        </div>

        {/* Section 5: Recent prescriptions */}
        <div className="home-section-container">
          <p className="home-section-label">RECENT PRESCRIPTIONS</p>
          {recentPrescriptions.length > 0 ? (
            <div className="recent-presc-list">
              {recentPrescriptions.map((rec, i) => {
                const symptomsText = rec.symptoms || "Prescription Report";
                const dateText = new Date(rec.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });
                const medCount = rec.medicines?.length || 0;
                const chipText = `${medCount} ${medCount === 1 ? 'medicine' : 'medicines'}`;

                return (
                  <div
                    key={rec.id || i}
                    className="recent-presc-card"
                    onClick={() => navigate('/card', { state: { prescriptionData: rec } })}
                    role="button"
                    tabIndex={0}
                    onKeyDown={e => e.key === 'Enter' && navigate('/card', { state: { prescriptionData: rec } })}
                  >
                    <div className="recent-presc-left">
                      <FileText size={24} className="recent-presc-icon" />
                    </div>
                    <div className="recent-presc-info">
                      <h4 className="recent-presc-symptoms font-semibold">{symptomsText}</h4>
                      <p className="recent-presc-date text-sm">{dateText}</p>
                      <div className="recent-presc-chip-container">
                        <span className="recent-presc-chip">{chipText}</span>
                      </div>
                    </div>
                    <ChevronRight size={18} className="recent-presc-chevron" />
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="recent-empty">
              <p className="text-muted text-sm">No recent prescriptions found.</p>
              <button className="btn btn-secondary btn-sm mt-2" onClick={() => navigate('/intake')}>
                Scan Prescription
              </button>
            </div>
          )}
          {recentPrescriptions.length > 0 && (
            <div className="recent-see-all-container">
              <span className="recent-see-all-link" onClick={() => navigate('/history')}>
                See all prescriptions →
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
