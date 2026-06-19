import React, { useState, useEffect, useRef, useMemo } from 'react';
import { ChevronDown, Check, Flame, Calendar as CalendarIcon } from 'lucide-react';
import * as idb from 'idb-keyval';
import { calculateAdherenceState, calculateStreak } from '../../lib/adherence';
import { useTranslation } from '../../lib/i18n';
import './AdherenceCalendarStrip.css';

export const AdherenceCalendarStrip = ({ schedule, onDoseStatusChange, selectedDay: selectedDayProp, onDayChange }) => {
  // Controlled mode: if selectedDay + onDayChange are passed from parent, use them.
  // Uncontrolled fallback: manage own state (backward compatible).
  const [selectedDayInternal, setSelectedDayInternal] = useState(new Date().toISOString().split('T')[0]);
  const selectedDay = selectedDayProp !== undefined ? selectedDayProp : selectedDayInternal;
  const setSelectedDay = (date) => {
    if (onDayChange) onDayChange(date);
    else setSelectedDayInternal(date);
  };
  const [takenIds, setTakenIds] = useState([]);
  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
  const todayRef = useRef(null);
  const scrollContainerRef = useRef(null);
  const { t, lang } = useTranslation();

  // Load taken logs from localStorage/idb on mount
  useEffect(() => {
    const loadTakenLogs = () => {
      try {
        const logs = JSON.parse(localStorage.getItem('taken_today') || '[]');
        setTakenIds(logs);
      } catch (err) {
        console.error('Failed to load taken logs', err);
      }
    };
    loadTakenLogs();
    
    // Listen for storage events (if changed elsewhere, e.g. schedule screen)
    window.addEventListener('storage', loadTakenLogs);
    return () => window.removeEventListener('storage', loadTakenLogs);
  }, []);

  // Sync state changes back up to parent components
  const updateTakenLogs = (newLogs) => {
    setTakenIds(newLogs);
    localStorage.setItem('taken_today', JSON.stringify(newLogs));
    if (onDoseStatusChange) {
      onDoseStatusChange(newLogs);
    }
  };

  // Generate a rolling window of 22 days: 14 days in past, today, 7 days in future
  const calendarDays = useMemo(() => {
    const days = [];
    const today = new Date();
    const localeStr = lang === 'en' ? 'en-US' : (lang === 'hi' ? 'hi-IN' : 'mr-IN');
    for (let i = -14; i <= 7; i++) {
      const d = new Date(today);
      d.setDate(today.getDate() + i);
      const isoString = d.toISOString().split('T')[0];
      const weekday = d.toLocaleDateString(localeStr, { weekday: 'short' });
      const dayNum = d.getDate();
      const monthYear = d.toLocaleDateString(localeStr, { month: 'long', year: 'numeric' });
      days.currentMonthYear = monthYear;
      days.push({
        isoDate: isoString,
        weekday,
        dayNum,
        monthYear,
        isToday: isoString === todayStr,
        isFuture: isoString > todayStr
      });
    }
    return days;
  }, [todayStr, lang]);

  // Current selected day metadata
  const selectedDayData = useMemo(() => {
    const localeStr = lang === 'en' ? 'en-US' : (lang === 'hi' ? 'hi-IN' : 'mr-IN');
    return calendarDays.find(d => d.isoDate === selectedDay) || {
      isoDate: selectedDay,
      monthYear: new Date(selectedDay).toLocaleDateString(localeStr, { month: 'long', year: 'numeric' })
    };
  }, [selectedDay, calendarDays, lang]);

  // Scroll to today on initial mount
  useEffect(() => {
    if (todayRef.current) {
      todayRef.current.scrollIntoView({
        behavior: 'auto',
        block: 'nearest',
        inline: 'center'
      });
    }
  }, []);

  // Compute adherence state for each day in the strip
  const dayStates = useMemo(() => {
    const states = {};
    calendarDays.forEach(day => {
      states[day.isoDate] = calculateAdherenceState(day.isoDate, schedule, takenIds);
    });
    return states;
  }, [calendarDays, schedule, takenIds]);

  // Compute current streak using the shared utility
  const currentStreak = useMemo(() => {
    return calculateStreak(schedule, takenIds);
  }, [schedule, takenIds]);

  // Status subtitle copy mapping (strictly calm, non-alarmist, non-clinical)
  const statusSubtitle = useMemo(() => {
    const state = dayStates[selectedDay];
    if (state === 'adherent') return t('calendar.allCompleted');
    if (state === 'overdue') return t('calendar.dosesPending');
    if (state === 'pending') {
      const dayDoses = schedule.filter(s => s.start_date <= selectedDay && s.end_date >= selectedDay);
      return dayDoses.length > 0 ? t('calendar.detailsPending') : t('calendar.noScheduled');
    }
    return t('calendar.noScheduled');
  }, [selectedDay, dayStates, schedule, t]);

  // Mark all doses for selected day as taken (tactile tap-to-complete loop)
  const handleMarkDayAsTaken = () => {
    if (selectedDayData.isFuture) return; // Future write-lock guard
    
    const dayDoses = schedule.filter(s => {
      if (!s.start_date || !s.end_date) return false;
      return s.start_date <= selectedDay && s.end_date >= selectedDay;
    });

    if (dayDoses.length === 0) return;

    // Trigger haptic vibration (Correction #3: iOS Safari safe wrap)
    if ('vibrate' in navigator) {
      navigator.vibrate(50);
    }

    const newLogs = [...takenIds];
    let logsUpdated = false;

    dayDoses.forEach(dose => {
      const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDay}`;
      if (!newLogs.includes(id)) {
        newLogs.push(id);
        logsUpdated = true;
      }
    });

    if (logsUpdated) {
      updateTakenLogs(newLogs);
    }
  };

  const handleDaySelect = (day) => {
    // If it's already selected and has untaken doses, mark them as taken (tap feedback loop)
    if (selectedDay === day.isoDate) {
      const state = dayStates[day.isoDate];
      if ((state === 'overdue' || state === 'pending') && !day.isFuture) {
        handleMarkDayAsTaken();
      }
    } else {
      setSelectedDay(day.isoDate);
    }
  };

  return (
    <div className="adherence-calendar-strip card">
      {/* Header Info Area */}
      <div className="calendar-header-row">
        <div className="calendar-meta-info">
          <span className="calendar-month-year font-display">
            {selectedDayData.monthYear}
          </span>
          <span className="calendar-status-subtitle">
            {statusSubtitle}
          </span>
        </div>
        
        <div className="adherence-streak-badge">
          <Flame size={14} className="streak-icon" />
          <span>{t('calendar.streak', { count: currentStreak })}</span>
        </div>
      </div>

      {/* Horizontal Scroll Track */}
      <div className="calendar-scroll-track" ref={scrollContainerRef}>
        {calendarDays.map((day) => {
          const state = dayStates[day.isoDate];
          const isSelected = selectedDay === day.isoDate;
          
          let stateClass = 'state-pending'; // State 3
          let titleText = t('calendar.dosesPendingLabel');
          
          if (state === 'adherent') {
            stateClass = 'state-adherent'; // State 1: Solid teal
            titleText = t('calendar.allCompletedLabel');
          } else if (state === 'overdue') {
            stateClass = 'state-overdue'; // State 2: Hollow amber outline (Correction #1)
            titleText = t('calendar.notMarkedLabel'); // Correction #2: Neutral copy
          } else if (state === 'empty') {
            stateClass = 'state-empty'; // State 3 variant: Hollow grey, no doses
            titleText = t('calendar.noScheduledLabel');
          }

          return (
            <div
              key={day.isoDate}
              ref={day.isToday ? todayRef : null}
              className={`calendar-day-cell ${isSelected ? 'is-selected' : ''} ${day.isToday ? 'is-today' : ''} ${day.isFuture ? 'is-future' : ''}`}
              onClick={() => handleDaySelect(day)}
              role="button"
              tabIndex={0}
              aria-label={`${day.weekday} ${day.dayNum}, ${titleText}`}
              title={`${day.weekday} ${day.dayNum} - ${titleText}`}
            >
              <span className="cell-weekday">{day.weekday}</span>
              <span className="cell-day-num">{day.dayNum}</span>
              <span className={`cell-status-dot ${stateClass}`} />
            </div>
          );
        })}
      </div>

      {/* Selected Day Quick Action Card */}
      {(() => {
        const dayDoses = schedule.filter(s => s.start_date <= selectedDay && s.end_date >= selectedDay);
        const state = dayStates[selectedDay];
        const isFuture = selectedDayData.isFuture;

        if (dayDoses.length > 0) {
          const allTaken = state === 'adherent';
          return (
            <div className="selected-day-detail">
              <div className="selected-day-info">
                <span className="detail-med-count">
                  {t(dayDoses.length === 1 ? 'calendar.doseScheduled' : 'calendar.dosesScheduled', { count: dayDoses.length })}
                </span>
              </div>
              {!allTaken && !isFuture && (
                <button className="btn btn-primary btn-sm mark-taken-btn" onClick={handleMarkDayAsTaken}>
                  <Check size={14} /> {t('calendar.markAllTaken')}
                </button>
              )}
              {allTaken && (
                <div className="all-completed-success">
                  <Check size={14} className="success-icon" />
                  <span>{t('calendar.dosesLogged')}</span>
                </div>
              )}
              {isFuture && (
                <div className="future-schedule-locked">
                  <CalendarIcon size={14} />
                  <span>{t('calendar.schedulePreview')}</span>
                </div>
              )}
            </div>
          );
        }
        return null;
      })()}
    </div>
  );
};
