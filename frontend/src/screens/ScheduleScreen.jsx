import React, { useState, useMemo, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronDown, Check, Bell, Settings, RefreshCw, Flame, Phone } from 'lucide-react';
import gsap from 'gsap';
import { get, set } from 'idb-keyval';
import { useAppState } from '../hooks/useAppState';
import { db } from '../lib/db';
import { calculateStreak, getStreakLabel } from '../lib/schedule/streak';
import { wireScheduleEntryNotifications, requestNotificationPermission } from '../lib/notifications/push';
import { calculateAdherenceState } from '../lib/adherence';
import { useTranslation } from '../lib/i18n';
import { CalendarPickerBottomSheet } from '../components/ui/CalendarPickerBottomSheet';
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

const SLOT_HOURS = {
  morning: 9,
  afternoon: 13,
  evening: 20,
  bedtime: 22,
  night: 22,
  as_needed: 0,
};

export const ScheduleScreen = () => {
  const navigate = useNavigate();
  const { schedule, setSchedule } = useAppState();
  const { lang, t, localeStr } = useTranslation();

  const [selectedDay, setSelectedDay] = useState(new Date().toISOString().split('T')[0]);
  const [takenIds, setTakenIds] = useState([]);
  const [selectedMed, setSelectedMed] = useState(null);
  const [reminderEnabled, setReminderEnabled] = useState(true);
  const [refillAlertEnabled, setRefillAlertEnabled] = useState(true);
  const [snoozeOption, setSnoozeOption] = useState('15');
  const [streak, setStreak] = useState(0);
  const [pickerOpen, setPickerOpen] = useState(false);

  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
  const todayRef = useRef(null);
  const dayRefs = useRef({});
  const scrollContainerRef = useRef(null);

  // Generate a rolling window of dates spanning 90 days before today and 365 days forward, with month dividers
  const calendarDaysAndMarkers = useMemo(() => {
    const items = [];
    const today = new Date();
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
        isPast: isoString < todayStr,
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
  }, [todayStr, localeStr]);

  const selectedDayData = useMemo(() => {
    const found = calendarDaysAndMarkers.find(d => !d.isMonthMarker && d.isoDate === selectedDay);
    return found || {
      isoDate: selectedDay,
      monthYear: new Date(selectedDay).toLocaleDateString(localeStr, { month: 'long', year: 'numeric' })
    };
  }, [selectedDay, calendarDaysAndMarkers, localeStr]);

  const dayStates = useMemo(() => {
    const states = {};
    calendarDaysAndMarkers.forEach(day => {
      if (!day.isMonthMarker) {
        states[day.isoDate] = calculateAdherenceState(day.isoDate, schedule, takenIds);
      }
    });
    return states;
  }, [calendarDaysAndMarkers, schedule, takenIds]);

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

  // Load taken IDs from IndexedDB
  useEffect(() => {
    const load = async () => {
      const stored = await get(TAKEN_KEY) || [];
      setTakenIds(stored);
      setStreak(calculateStreak(stored, schedule));
    };
    load();
  }, [schedule]);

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

  const isDoseLocked = (dose, dateStr) => {
    if (dateStr !== todayStr) return true;
    const slot = dose.time_of_day || 'morning';
    const scheduledHour = SLOT_HOURS[slot] || 0;
    const now = new Date();
    const currentHour = now.getHours();
    return currentHour < scheduledHour;
  };

  const handleToggle = async (dose, event) => {
    if (isDoseLocked(dose, selectedDay)) return;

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
        <h2 className="font-display" style={{ fontSize: '1.75rem' }}>{t('schedule.title')}</h2>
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
        </div>

        {/* Horizontal Scroll Track */}
        <div className="calendar-scroll-track" ref={scrollContainerRef} role="tablist" aria-label="Select day">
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
                key={item.isoDate}
                ref={el => {
                  if (item.isToday) todayRef.current = el;
                  dayRefs.current[item.isoDate] = el;
                }}
                className={`calendar-day-cell ${isSelected ? 'is-selected' : ''} ${item.isToday ? 'is-today' : ''} ${item.isFuture ? 'is-future' : ''} ${item.isPast ? 'is-past' : ''}`}
                onClick={() => setSelectedDay(item.isoDate)}
                role="tab"
                aria-selected={isSelected}
                aria-label={`${item.weekday} ${item.dayNum}${item.isToday ? ' (today)' : ''}, ${titleText}`}
                title={`${item.weekday} ${item.dayNum} - ${titleText}`}
                tabIndex={0}
                onKeyDown={e => e.key === 'Enter' && setSelectedDay(item.isoDate)}
              >
                <span className="cell-weekday">{item.weekday}</span>
                <span className="cell-day-num">{item.dayNum}</span>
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
            <h3 className="font-display" style={{ fontSize: '1.5rem', marginBottom: 8 }}>{t('schedule.noDosesToday')}</h3>
            <p style={{ marginBottom: 20, color: 'var(--color-text-muted)', fontSize: '0.9375rem' }}>
              {t('schedule.scanHint')}
            </p>
            <button className="btn btn-primary" onClick={() => navigate('/intake')}>
              {t('schedule.scanBtn')}
            </button>
          </div>
        ) : (
          TIME_ORDER.filter(slot => grouped[slot]).map(slot => (
            <div key={slot} className="time-group">
              <p className="time-group-label">{t('schedule.timeLabels.' + slot) || slot}</p>
              {grouped[slot].map((dose, i) => {
                const taken = isTaken(dose);
                const locked = isDoseLocked(dose, selectedDay);
                return (
                  <div key={i} className={`dose-row ${taken ? 'taken' : ''}`}>
                    <div
                      className={`dose-circle ${taken ? 'taken' : ''} ${locked && !taken ? 'locked' : ''}`}
                      onClick={e => !taken && !locked && handleToggle(dose, e)}
                      role="button"
                      aria-label={taken ? t('schedule.aria.taken', { medicine_name: dose.medicine_name }) : t('schedule.aria.markTaken', { medicine_name: dose.medicine_name })}
                      tabIndex={taken || locked ? -1 : 0}
                      onKeyDown={e => !taken && !locked && e.key === 'Enter' && handleToggle(dose, e)}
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
                      aria-label={t('schedule.aria.settings', { medicine_name: dose.medicine_name })}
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
          <div className="drawer" role="dialog" aria-modal="true" aria-label={t('schedule.drawer.title', { medicine_name: selectedMed.medicine_name })}>
            <div className="drawer-handle" />
            <div className="drawer-header">
              <h3 className="font-display">{selectedMed.medicine_name}</h3>
              <p className="text-muted text-sm">{selectedMed.dosage} · {t('schedule.timeLabels.' + (selectedMed.time_of_day || 'morning'))}</p>
            </div>
            <div className="drawer-content">
              {/* Reminder toggle */}
              <div className="setting-row">
                <div className="setting-info">
                  <Bell size={18} color="var(--color-primary)" />
                  <span>{t('schedule.drawer.reminder')}</span>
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
                    <span className="setting-indent">{t('schedule.drawer.reminderTime')}</span>
                  </div>
                  <input type="time" defaultValue="09:00" className="time-picker" aria-label="Set reminder time" />
                </div>
              )}

              {/* Snooze */}
              {reminderEnabled && (
                <div className="setting-row snooze-row">
                  <div className="setting-info">
                    <span className="setting-indent">{t('schedule.drawer.snooze')}</span>
                  </div>
                  <div className="snooze-options">
                    {[['5', t('schedule.drawer.snoozeOptions.5')], ['15', t('schedule.drawer.snoozeOptions.15')], ['60', t('schedule.drawer.snoozeOptions.60')]].map(([val, label]) => (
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
                  <span>{t('schedule.drawer.refillAlert')}</span>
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
                  <span>{t('schedule.drawer.helpline')}</span>
                  <a href="tel:18001808080" className="refill-link">1800-180-8080</a>
                </div>
              )}

              {/* Course end date */}
              {selectedMed.end_date && (
                <div className="setting-row">
                  <div className="setting-info">
                    <span className="setting-indent">{t('schedule.drawer.courseEnds')}</span>
                  </div>
                  <span className="course-end-date">
                    {new Date(selectedMed.end_date).toLocaleDateString(lang === 'en' ? 'en-IN' : (lang === 'hi' ? 'hi-IN' : 'mr-IN'), { day: 'numeric', month: 'short' })}
                  </span>
                </div>
              )}
            </div>
            <div className="drawer-footer">
              <button className="btn btn-primary btn-full" onClick={() => setSelectedMed(null)}>
                {t('schedule.drawer.done')}
              </button>
            </div>
          </div>
        </>
      )}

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
