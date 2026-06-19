import React, { useState, useMemo, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Check, Bell, Settings, RefreshCw, Flame, Phone } from 'lucide-react';
import gsap from 'gsap';
import { get, set } from 'idb-keyval';
import { useAppState } from '../hooks/useAppState';
import { db } from '../lib/db';
import { calculateStreak, getStreakLabel } from '../lib/schedule/streak';
import { wireScheduleEntryNotifications, requestNotificationPermission } from '../lib/notifications/push';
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

function getWeekDays() {
  const today = new Date();
  const days = [];
  const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  for (let i = -2; i <= 4; i++) {
    const d = new Date(today);
    d.setDate(today.getDate() + i);
    days.push({
      day: dayNames[d.getDay()],
      date: d.getDate(),
      isToday: i === 0,
      isPast: i < 0,
      isFuture: i > 0,
      isoDate: d.toISOString().split('T')[0],
    });
  }
  return days;
}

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

  const weekDays = useMemo(() => getWeekDays(), []);

  // Load taken IDs from IndexedDB
  useEffect(() => {
    const load = async () => {
      const stored = await get(TAKEN_KEY) || [];
      setTakenIds(stored);
      setStreak(calculateStreak(stored, schedule));
    };
    load();
  }, [schedule]);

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

  // Calculate which days have all doses taken (for calendar indicators)
  const dayCompletionStatus = useMemo(() => {
    const status = {};
    weekDays.forEach(wd => {
      const isoDate = wd.isoDate;
      const dayDoses = schedule.filter(s => {
        if (!s.start_date || !s.end_date) return true;
        return s.start_date <= isoDate && s.end_date >= isoDate;
      });
      if (dayDoses.length === 0) {
        status[isoDate] = 'none';
        return;
      }
      const allTaken = dayDoses.every(d => {
        const id = `${d.medicine_name}-${d.time_of_day}-${isoDate}`;
        return takenIds.includes(id);
      });
      const anyTaken = dayDoses.some(d => {
        const id = `${d.medicine_name}-${d.time_of_day}-${isoDate}`;
        return takenIds.includes(id);
      });
      status[isoDate] = allTaken ? 'complete' : anyTaken ? 'partial' : 'pending';
    });
    return status;
  }, [weekDays, schedule, takenIds]);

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

      {/* 7-Day Strip */}
      <div className="calendar-strip" role="tablist" aria-label="Select day">
        {weekDays.map((d, i) => {
          const status = dayCompletionStatus[d.isoDate];
          return (
            <div
              key={i}
              className={`cal-day ${d.isoDate === selectedDay ? 'active' : ''} ${d.isPast ? 'past' : ''} ${d.isFuture ? 'future' : ''}`}
              onClick={() => setSelectedDay(d.isoDate)}
              role="tab"
              aria-selected={d.isoDate === selectedDay}
              aria-label={`${d.day} ${d.date}${d.isToday ? ' (today)' : ''}`}
            >
              <span className="cal-weekday">{d.day}</span>
              <span className="cal-date">{d.date}</span>
              {status === 'complete' && (
                <span className="cal-indicator cal-indicator--complete" aria-label="All doses taken">
                  <Check size={9} strokeWidth={3} />
                </span>
              )}
              {status === 'partial' && (
                <span className="cal-indicator cal-indicator--partial" aria-label="Some doses taken" />
              )}
            </div>
          );
        })}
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
