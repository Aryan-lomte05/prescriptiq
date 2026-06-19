import React, { useState, useEffect, useRef, useMemo } from 'react';
import { ChevronDown, Check, Flame, Calendar as CalendarIcon } from 'lucide-react';
import * as idb from 'idb-keyval';
import { calculateAdherenceState, calculateStreak } from '../../lib/adherence';
import { useTranslation } from '../../lib/i18n';
import { CalendarPickerBottomSheet } from './CalendarPickerBottomSheet';
import './AdherenceCalendarStrip.css';

export const AdherenceCalendarStrip = ({ schedule, onDoseStatusChange, selectedDay: selectedDayProp, onDayChange, compact = false }) => {
  // Controlled mode: if selectedDay + onDayChange are passed from parent, use them.
  // Uncontrolled fallback: manage own state (backward compatible).
  const [selectedDayInternal, setSelectedDayInternal] = useState(new Date().toISOString().split('T')[0]);
  const selectedDay = selectedDayProp !== undefined ? selectedDayProp : selectedDayInternal;
  const setSelectedDay = (date) => {
    if (onDayChange) onDayChange(date);
    else setSelectedDayInternal(date);
  };
  const [takenIds, setTakenIds] = useState([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  
  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
  const todayRef = useRef(null);
  const dayRefs = useRef({});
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

  // Generate a rolling window of dates spanning 90 days before today and 365 days forward, with month dividers
  const calendarDaysAndMarkers = useMemo(() => {
    const items = [];
    const today = new Date();
    const localeStr = lang === 'en' ? 'en-US' : (lang === 'hi' ? 'hi-IN' : 'mr-IN');
    let prevMonthYear = null;

    for (let i = -90; i <= 365; i++) {
      const d = new Date(today);
      d.setDate(today.getDate() + i);
      const isoString = d.toLocaleDateString('en-CA'); // standard YYYY-MM-DD
      const weekday = d.toLocaleDateString(localeStr, { weekday: 'short' });
      const dayNum = d.getDate();
      const monthYear = d.toLocaleDateString(localeStr, { month: 'long', year: 'numeric' });
      const monthShortYear = d.toLocaleDateString(localeStr, { month: 'short', year: 'numeric' });

      const dayObj = {
        isoDate: isoString,
        weekday,
        dayNum,
        monthYear,
        isToday: isoString === todayStr,
        isFuture: isoString > todayStr
      };

      if (prevMonthYear && prevMonthYear !== monthYear) {
        items.push({
          isMonthMarker: true,
          label: monthShortYear,
          key: `marker-${isoString}`
        });
      }
      prevMonthYear = monthYear;
      items.push(dayObj);
    }
    return items;
  }, [todayStr, lang]);

  // Current selected day metadata
  const selectedDayData = useMemo(() => {
    const localeStr = lang === 'en' ? 'en-US' : (lang === 'hi' ? 'hi-IN' : 'mr-IN');
    const found = calendarDaysAndMarkers.find(d => !d.isMonthMarker && d.isoDate === selectedDay);
    return found || {
      isoDate: selectedDay,
      monthYear: new Date(selectedDay).toLocaleDateString(localeStr, { month: 'long', year: 'numeric' })
    };
  }, [selectedDay, calendarDaysAndMarkers, lang]);

  // Scroll to selected day/today on mount & selection changes
  useEffect(() => {
    const target = selectedDay && dayRefs.current[selectedDay] ? dayRefs.current[selectedDay] : todayRef.current;
    if (target) {
      target.scrollIntoView({
        behavior: 'instant',
        block: 'nearest',
        inline: 'center'
      });
    }
  }, [selectedDay]);

  // Compute adherence state for each day in the strip
  const dayStates = useMemo(() => {
    const states = {};
    calendarDaysAndMarkers.forEach(item => {
      if (!item.isMonthMarker) {
        states[item.isoDate] = calculateAdherenceState(item.isoDate, schedule, takenIds);
      }
    });
    return states;
  }, [calendarDaysAndMarkers, schedule, takenIds]);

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
    <div className={`adherence-calendar-strip card ${compact ? 'is-compact' : ''}`}>
      {/* Header Info Area */}
      <div className="calendar-header-row">
        <div className="calendar-meta-info">
          <button 
            className="calendar-month-year-btn font-display" 
            onClick={() => setPickerOpen(true)}
            aria-label="Open calendar picker"
          >
            <span>{selectedDayData.monthYear}</span>
            <ChevronDown size={16} className="chevron-icon" />
          </button>
          <span className="calendar-status-subtitle">
            {statusSubtitle}
          </span>
        </div>
        
        {!compact && (
          <div className="adherence-streak-badge">
            <Flame size={14} className="streak-icon" />
            <span>{t('calendar.streak', { count: currentStreak })}</span>
          </div>
        )}
      </div>

      {/* Horizontal Scroll Track */}
      <div className="calendar-scroll-track" ref={scrollContainerRef}>
        {calendarDaysAndMarkers.map((item) => {
          if (item.isMonthMarker) {
            return (
              <div key={item.key} className="calendar-month-marker">
                {item.label}
              </div>
            );
          }

          const state = dayStates[item.isoDate];
          const isSelected = selectedDay === item.isoDate;
          
          let stateClass = 'state-pending'; // State 3
          let titleText = t('calendar.dosesPendingLabel');
          
          if (state === 'adherent') {
            stateClass = 'state-adherent'; // State 1: Solid teal
            titleText = t('calendar.allCompletedLabel');
          } else if (state === 'overdue') {
            stateClass = 'state-overdue'; // State 2: Hollow amber outline
            titleText = t('calendar.notMarkedLabel');
          } else if (state === 'empty') {
            stateClass = 'state-empty'; // State 3 variant: Hollow grey, no doses
            titleText = t('calendar.noScheduledLabel');
          }

          return (
            <div
              key={item.isoDate}
              ref={el => {
                if (item.isToday) todayRef.current = el;
                dayRefs.current[item.isoDate] = el;
              }}
              className={`calendar-day-cell ${isSelected ? 'is-selected' : ''} ${item.isToday ? 'is-today' : ''} ${item.isFuture ? 'is-future' : ''}`}
              onClick={() => handleDaySelect(item)}
              role="button"
              tabIndex={0}
              aria-label={`${item.weekday} ${item.dayNum}, ${titleText}`}
              title={`${item.weekday} ${item.dayNum} - ${titleText}`}
            >
              <span className="cell-weekday">{item.weekday}</span>
              <span className="cell-day-num">{item.dayNum}</span>
              <span className={`cell-status-dot ${stateClass}`} />
            </div>
          );
        })}
      </div>

      {/* Selected Day Quick Action Card */}
      {!compact && (() => {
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

      <CalendarPickerBottomSheet
        isOpen={pickerOpen}
        onClose={() => setPickerOpen(false)}
        selectedDate={selectedDay}
        onDateSelect={(date) => setSelectedDay(date)}
        lang={lang}
      />
    </div>
  );
};
