import React, { useState, useMemo, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Check, Bell, Settings, RefreshCw, Flame, Phone } from 'lucide-react';
import gsap from 'gsap';
import { get, set } from 'idb-keyval';
import { useAppState } from '../hooks/useAppState';
import { db } from '../lib/db';
import { calculateStreak, getStreakLabel } from '../lib/schedule/streak';
import { wireScheduleEntryNotifications, requestNotificationPermission } from '../lib/notifications/push';
import { calculateAdherenceState } from '../lib/adherence';
import './ScheduleScreen.css';

const TIME_LABELS = {
  morning: 'Morning — 9:00 AM',
  afternoon: 'Afternoon — 1:00 PM',
  evening: 'Evening — 8:00 PM',
  bedtime: 'Night — 10:00 PM',
  night: 'Night — 10:00 PM',
  as_needed: 'As Needed',
};
const TIME_ORDER = ['morning', 'afternoon', 'evening', 'bedtime', 'night', 'as_needed'];
const TAKEN_KEY = 'prescriptiq_taken_doses';

// Dynamic date generation is now handled inside the component with useMemo.

export const ScheduleScreen = () => {
  const navigate = useNavigate();
  const { schedule, setSchedule } = useAppState();

  const [selectedDay, setSelectedDay] = useState(new Date().toISOString().split('T')[0]);
  const [takenIds, setTakenIds] = useState([]);
  const [selectedMed, setSelectedMed] = useState(null);
  const [reminderEnabled, setReminderEnabled] = useState(true);
  const [refillAlertEnabled, setRefillAlertEnabled] = useState(true);
  const [snoozeOption, setSnoozeOption] = useState('15');
  const [streak, setStreak] = useState(0);

  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
  const todayRef = useRef(null);
  const scrollContainerRef = useRef(null);

  const calendarDays = useMemo(() => {
    const days = [];
    const today = new Date();
    for (let i = -30; i <= 60; i++) {
      const d = new Date(today);
      d.setDate(today.getDate() + i);
      const isoString = d.toISOString().split('T')[0];
      const weekday = d.toLocaleDateString('en-US', { weekday: 'short' });
      const dayNum = d.getDate();
      const monthYear = d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
      days.push({
        isoDate: isoString,
        weekday,
        dayNum,
        monthYear,
        isToday: isoString === todayStr,
        isPast: isoString < todayStr,
        isFuture: isoString > todayStr
      });
    }
    return days;
  }, [todayStr]);

  const selectedDayData = useMemo(() => {
    return calendarDays.find(d => d.isoDate === selectedDay) || {
      isoDate: selectedDay,
      monthYear: new Date(selectedDay).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
    };
  }, [selectedDay, calendarDays]);

  const dayStates = useMemo(() => {
    const states = {};
    calendarDays.forEach(day => {
      states[day.isoDate] = calculateAdherenceState(day.isoDate, schedule, takenIds);
    });
    return states;
  }, [calendarDays, schedule, takenIds]);

  const statusSubtitle = useMemo(() => {
    const state = dayStates[selectedDay];
    if (state === 'adherent') return 'All doses completed for this day';
    if (state === 'overdue') return 'Doses not marked as taken';
    if (state === 'pending') {
      const dayDoses = schedule.filter(s => s.start_date <= selectedDay && s.end_date >= selectedDay);
      return dayDoses.length > 0 ? 'Dose details pending' : 'No doses scheduled';
    }
    return 'No doses scheduled';
  }, [selectedDay, dayStates, schedule]);

  // Load taken IDs from IndexedDB
  useEffect(() => {
    const load = async () => {
      const stored = await get(TAKEN_KEY) || [];
      setTakenIds(stored);
      setStreak(calculateStreak(stored, schedule));
    };
    load();
  }, [schedule]);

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

  const daySchedule = useMemo(() => {
    return schedule.filter(s => {
      if (!s.start_date || !s.end_date) return true;
      return s.start_date <= selectedDay && s.end_date >= selectedDay;
    });
  }, [schedule, selectedDay]);

  const grouped = useMemo(() => {
    const groups = {};
    daySchedule.forEach(dose => {
      const slot = dose.time_of_day || 'morning';
      if (!groups[slot]) groups[slot] = [];
      groups[slot].push(dose);
    });
    return groups;
  }, [daySchedule]);

  const handleToggle = async (dose, event) => {
    const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDay}`;
    if (takenIds.includes(id)) return;

    if (navigator.vibrate) navigator.vibrate(50);

    const row = event.currentTarget.closest('.dose-row');
    const circle = row?.querySelector('.dose-circle');
    if (circle) {
      gsap.to(circle, { backgroundColor: 'var(--color-success)', borderColor: 'var(--color-success)', scale: 1.2, duration: 0.18, ease: 'back.out(2)' });
      gsap.to(circle, { scale: 1, duration: 0.15, delay: 0.18 });
    }
    const nameEl = row?.querySelector('.dose-name');
    if (nameEl) {
      gsap.to(nameEl, { opacity: 0.5, duration: 0.3, delay: 0.1 });
    }

    const newTaken = [...takenIds, id];
    setTakenIds(newTaken);
    await set(TAKEN_KEY, newTaken);

    // Recalculate streak
    setStreak(calculateStreak(newTaken, schedule));
  };

  const isTaken = (dose) => {
    const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDay}`;
    return takenIds.includes(id);
  };

  const handleReminderToggle = async (dose, enabled) => {
    setReminderEnabled(enabled);
    if (enabled) {
      const granted = await requestNotificationPermission();
      if (granted) wireScheduleEntryNotifications(dose);
    }
  };

  return (
    <div className="schedule-screen">
      <div className="schedule-header">
        <button className="back-btn" onClick={() => navigate('/home')} aria-label="Go back">
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.75rem' }}>Schedule</h2>
        {streak > 0 ? (
          <div className="streak-chip" aria-label={`${streak}-day streak`}>
            <Flame size={14} style={{ marginRight: 4 }} />
            {getStreakLabel(streak)}
          </div>
        ) : (
          <div style={{ width: 80 }} />
        )}
      </div>

      {/* Dynamic Scrolling Calendar Strip */}
      <div className="calendar-strip">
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
        </div>

        {/* Horizontal Scroll Track */}
        <div className="calendar-scroll-track" ref={scrollContainerRef} role="tablist" aria-label="Select day">
          {calendarDays.map((day) => {
            const state = dayStates[day.isoDate];
            const isSelected = selectedDay === day.isoDate;
            
            let stateClass = 'state-pending';
            let titleText = 'Doses pending';
            
            if (state === 'adherent') {
              stateClass = 'state-adherent';
              titleText = 'All doses completed';
            } else if (state === 'overdue') {
              stateClass = 'state-overdue';
              titleText = 'Not marked as taken';
            } else if (state === 'empty') {
              stateClass = 'state-empty';
              titleText = 'No doses scheduled';
            }

            return (
              <div
                key={day.isoDate}
                ref={day.isToday ? todayRef : null}
                className={`calendar-day-cell ${isSelected ? 'is-selected' : ''} ${day.isToday ? 'is-today' : ''} ${day.isFuture ? 'is-future' : ''} ${day.isPast ? 'is-past' : ''}`}
                onClick={() => setSelectedDay(day.isoDate)}
                role="tab"
                aria-selected={isSelected}
                aria-label={`${day.weekday} ${day.dayNum}${day.isToday ? ' (today)' : ''}, ${titleText}`}
                title={`${day.weekday} ${day.dayNum} - ${titleText}`}
                tabIndex={0}
                onKeyDown={e => e.key === 'Enter' && setSelectedDay(day.isoDate)}
              >
                <span className="cell-weekday">{day.weekday}</span>
                <span className="cell-day-num">{day.dayNum}</span>
                <span className={`cell-status-dot ${stateClass}`} />
              </div>
            );
          })}
        </div>
      </div>

      <div className="schedule-content">
        {daySchedule.length === 0 ? (
          <div className="schedule-empty">
            <RefreshCw size={40} color="var(--color-text-light)" style={{ margin: '0 auto 16px' }} />
            <h3 className="font-display" style={{ fontSize: '1.5rem', marginBottom: 8 }}>No doses today</h3>
            <p style={{ marginBottom: 20, color: 'var(--color-text-muted)', fontSize: '0.9375rem' }}>
              Scan a prescription to automatically build your schedule.
            </p>
            <button className="btn btn-primary" onClick={() => navigate('/intake')}>
              Scan Prescription
            </button>
          </div>
        ) : (
          TIME_ORDER.filter(slot => grouped[slot]).map(slot => (
            <div key={slot} className="time-group">
              <p className="time-group-label">{TIME_LABELS[slot] || slot}</p>
              {grouped[slot].map((dose, i) => {
                const taken = isTaken(dose);
                return (
                  <div key={i} className={`dose-row ${taken ? 'taken' : ''}`}>
                    <div
                      className={`dose-circle ${taken ? 'taken' : ''}`}
                      onClick={e => !taken && handleToggle(dose, e)}
                      role="button"
                      aria-label={taken ? `${dose.medicine_name} taken` : `Mark ${dose.medicine_name} as taken`}
                      tabIndex={taken ? -1 : 0}
                      onKeyDown={e => !taken && e.key === 'Enter' && handleToggle(dose, e)}
                    >
                      {taken && <Check size={14} color="#fff" strokeWidth={3} />}
                    </div>
                    <div className="dose-info">
                      <span className={`dose-name ${taken ? 'taken-text' : ''}`}>
                        {dose.medicine_name}
                        {dose.dosage && (
                          <span className="dose-dosage"> {dose.dosage}</span>
                        )}
                      </span>
                      {dose.food_instruction && (
                        <span className="dose-food">{dose.food_instruction}</span>
                      )}
                    </div>
                    <button
                      className="med-settings-btn"
                      onClick={() => { setSelectedMed(dose); setReminderEnabled(true); }}
                      aria-label={`Settings for ${dose.medicine_name}`}
                    >
                      <Settings size={17} />
                    </button>
                  </div>
                );
              })}
            </div>
          ))
        )}
      </div>

      {/* Settings Drawer */}
      {selectedMed && (
        <>
          <div className="drawer-overlay" onClick={() => setSelectedMed(null)} aria-hidden="true" />
          <div className="drawer" role="dialog" aria-modal="true" aria-label={`Settings for ${selectedMed.medicine_name}`}>
            <div className="drawer-handle" />
            <div className="drawer-header">
              <h3 className="font-display">{selectedMed.medicine_name}</h3>
              <p className="text-muted text-sm">{selectedMed.dosage} · {TIME_LABELS[selectedMed.time_of_day]}</p>
            </div>
            <div className="drawer-content">
              {/* Reminder toggle */}
              <div className="setting-row">
                <div className="setting-info">
                  <Bell size={18} color="var(--color-primary)" />
                  <span>Dose Reminder</span>
                </div>
                <label className="toggle-switch" aria-label="Toggle dose reminder">
                  <input
                    type="checkbox"
                    checked={reminderEnabled}
                    onChange={e => handleReminderToggle(selectedMed, e.target.checked)}
                  />
                  <span className="toggle-knob" />
                </label>
              </div>

              {/* Reminder time */}
              {reminderEnabled && (
                <div className="setting-row">
                  <div className="setting-info">
                    <span className="setting-indent">Reminder Time</span>
                  </div>
                  <input type="time" defaultValue="09:00" className="time-picker" aria-label="Set reminder time" />
                </div>
              )}

              {/* Snooze */}
              {reminderEnabled && (
                <div className="setting-row snooze-row">
                  <div className="setting-info">
                    <span className="setting-indent">Snooze</span>
                  </div>
                  <div className="snooze-options">
                    {[['5', '5 min'], ['15', '15 min'], ['60', '1 hr']].map(([val, label]) => (
                      <button
                        key={val}
                        className={`snooze-btn ${snoozeOption === val ? 'active' : ''}`}
                        onClick={() => setSnoozeOption(val)}
                        aria-pressed={snoozeOption === val}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Refill alert */}
              <div className="setting-row">
                <div className="setting-info">
                  <Flame size={18} color="var(--color-amber)" />
                  <span>Refill Alert (2 days before end)</span>
                </div>
                <label className="toggle-switch" aria-label="Toggle refill alert">
                  <input
                    type="checkbox"
                    checked={refillAlertEnabled}
                    onChange={e => setRefillAlertEnabled(e.target.checked)}
                  />
                  <span className="toggle-knob" />
                </label>
              </div>

              {/* Helpline */}
              {refillAlertEnabled && (
                <div className="refill-helpline">
                  <Phone size={13} />
                  <span>Jan Aushadhi Helpline: </span>
                  <a href="tel:18001808080" className="refill-link">1800-180-8080</a>
                </div>
              )}

              {/* Course end date */}
              {selectedMed.end_date && (
                <div className="setting-row">
                  <div className="setting-info">
                    <span className="setting-indent">Course ends</span>
                  </div>
                  <span className="course-end-date">
                    {new Date(selectedMed.end_date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}
                  </span>
                </div>
              )}
            </div>
            <div className="drawer-footer">
              <button className="btn btn-primary btn-full" onClick={() => setSelectedMed(null)}>
                Done
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
