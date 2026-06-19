import React, { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Check, Bell, Settings, RefreshCw, Flame, CalendarPlus } from 'lucide-react';
import gsap from 'gsap';
import { useAppState } from '../hooks/useAppState';
import { db } from '../lib/db';
import './ScheduleScreen.css';

const TIME_LABELS = {
  morning: 'Morning – 9:00 AM',
  afternoon: 'Afternoon – 1:00 PM',
  evening: 'Evening – 8:00 PM',
  bedtime: 'Night – 10:00 PM',
  night: 'Night – 10:00 PM',
  as_needed: 'As Needed'
};
const TIME_ORDER = ['morning', 'afternoon', 'evening', 'bedtime', 'night', 'as_needed'];

function getWeekDays() {
  const today = new Date();
  const days = [];
  const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  for (let i = -2; i <= 4; i++) {
    const d = new Date(today);
    d.setDate(today.getDate() + i);
    days.push({ day: dayNames[d.getDay()], date: d.getDate(), active: i === 0, isoDate: d.toISOString().split('T')[0] });
  }
  return days;
}

export const ScheduleScreen = () => {
  const navigate = useNavigate();
  const { schedule, setSchedule } = useAppState();
  const [selectedDay, setSelectedDay] = useState(new Date().toISOString().split('T')[0]);
  const [takenIds, setTakenIds] = useState(() => {
    try { return JSON.parse(localStorage.getItem('taken_today') || '[]'); } catch { return []; }
  });
  const [selectedMed, setSelectedMed] = useState(null);
  const [streak] = useState(4);

  if (schedule.length === 0) {
    return (
      <div className="schedule-screen">
        <div className="schedule-header">
          <button className="back-btn" onClick={() => navigate('/home')}>
            <ChevronLeft size={22} />
          </button>
          <h2 className="font-display" style={{ fontSize: '1.75rem' }}>Schedule</h2>
          <div style={{ width: 40 }} />
        </div>
        <div className="flex flex-col items-center justify-center flex-1 p-4 text-center">
          <CalendarPlus size={48} className="text-primary mb-4" />
          <h3 className="font-display text-2xl mb-2">No Medicines Scheduled</h3>
          <p className="text-muted mb-4">No medicines scheduled yet. Add a prescription to get started.</p>
          <button className="btn btn-primary" onClick={() => navigate('/intake')}>
            Scan Prescription
          </button>
        </div>
      </div>
    );
  }

  const weekDays = useMemo(() => getWeekDays(), []);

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

  const handleToggle = (dose, event) => {
    const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDay}`;
    if (takenIds.includes(id)) return;
    if (navigator.vibrate) navigator.vibrate(50);
    const row = event.currentTarget.closest('.dose-row');
    const circle = row?.querySelector('.dose-circle');
    if (circle && gsap) {
      gsap.to(circle, { backgroundColor: 'var(--color-success)', borderColor: 'var(--color-success)', scale: 1.15, duration: 0.2 });
      gsap.to(circle, { scale: 1, duration: 0.15, delay: 0.2 });
    }
    const newTaken = [...takenIds, id];
    setTakenIds(newTaken);
    localStorage.setItem('taken_today', JSON.stringify(newTaken));
  };

  const isTaken = (dose) => {
    const id = `${dose.medicine_name}-${dose.time_of_day}-${selectedDay}`;
    return takenIds.includes(id);
  };

  return (
    <div className="schedule-screen">
      <div className="schedule-header">
        <button className="back-btn" onClick={() => navigate('/home')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.75rem' }}>Schedule</h2>
        <div className="streak-chip">
          {streak}-day streak <span>🔥</span>
        </div>
      </div>

      {/* 7-Day Strip */}
      <div className="calendar-strip" role="tablist">
        {weekDays.map((d, i) => (
          <div
            key={i}
            className={`cal-day${d.isoDate === selectedDay ? ' active' : ''}`}
            onClick={() => setSelectedDay(d.isoDate)}
            role="tab"
            aria-selected={d.isoDate === selectedDay}
          >
            <span className="cal-weekday">{d.day}</span>
            <span className="cal-date">{d.date}</span>
          </div>
        ))}
      </div>

      <div className="schedule-content">
        {daySchedule.length === 0 ? (
          <div className="schedule-empty">
            <RefreshCw size={40} color="var(--color-text-light)" style={{ margin: '0 auto 16px' }} />
            <h3 className="font-display" style={{ fontSize: '1.5rem', marginBottom: 8 }}>No doses today</h3>
            <p style={{ marginBottom: 20, color: 'var(--color-text-muted)' }}>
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
                  <div key={i} className={`dose-row${taken ? ' taken' : ''}`}>
                    <div
                      className={`dose-circle${taken ? ' taken' : ''}`}
                      onClick={e => !taken && handleToggle(dose, e)}
                      role="button"
                      aria-label={`Mark ${dose.medicine_name} as taken`}
                    >
                      {taken && <Check size={14} color="#fff" strokeWidth={3} />}
                    </div>
                    <div className="dose-info">
                      <span className={`dose-name${taken ? ' taken-text' : ''}`}>
                        {dose.medicine_name} <span style={{ fontWeight: 400, color: 'var(--color-text-muted)' }}>{dose.dosage}</span>
                      </span>
                      {dose.food_instruction && (
                        <span className="dose-food">{dose.food_instruction}</span>
                      )}
                    </div>
                    <button
                      className="med-settings-btn"
                      onClick={() => setSelectedMed(dose)}
                      aria-label="Dose settings"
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
          <div className="drawer-overlay" onClick={() => setSelectedMed(null)} />
          <div className="drawer" role="dialog" aria-label="Dose settings">
            <div className="drawer-handle" />
            <div className="drawer-header">
              <h3 className="font-display">{selectedMed.medicine_name}</h3>
              <p className="text-muted text-sm">{selectedMed.dosage} · {TIME_LABELS[selectedMed.time_of_day]}</p>
            </div>
            <div className="drawer-content">
              <div className="setting-row">
                <div className="setting-info">
                  <Bell size={18} color="var(--color-primary)" />
                  <span>Dose Reminder</span>
                </div>
                <input type="checkbox" defaultChecked className="toggle" />
              </div>
              <div className="setting-row">
                <div className="setting-info">
                  <span style={{ marginLeft: 28, color: 'var(--color-text-muted)' }}>Reminder Time</span>
                </div>
                <input type="time" defaultValue="09:00" className="time-picker" />
              </div>
              <div className="setting-row">
                <div className="setting-info">
                  <Flame size={18} color="var(--color-amber)" />
                  <span>Refill Alert</span>
                </div>
                <input type="checkbox" defaultChecked className="toggle" />
              </div>
              {selectedMed.end_date && (
                <div className="setting-row">
                  <div className="setting-info">
                    <span style={{ marginLeft: 28, color: 'var(--color-text-muted)' }}>Course ends</span>
                  </div>
                  <span style={{ fontSize: '0.9rem', fontWeight: 600, color: 'var(--color-text-main)' }}>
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
