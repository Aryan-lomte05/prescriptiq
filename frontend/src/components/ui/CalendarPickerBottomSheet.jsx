import React, { useState, useEffect, useRef, useMemo } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useTranslation, getLocaleStr } from '../../lib/i18n';
import './CalendarPickerBottomSheet.css';

export const CalendarPickerBottomSheet = ({
  isOpen,
  onClose,
  selectedDate, // format: "YYYY-MM-DD"
  onDateSelect,
  lang: propLang
}) => {
  const [shouldRender, setShouldRender] = useState(isOpen);
  const [isClosing, setIsClosing] = useState(false);
  const [viewMode, setViewMode] = useState('calendar'); // 'calendar' | 'months' | 'years'
  const { lang: activeLang, t } = useTranslation();
  const currentLang = propLang || activeLang;
  
  // Parse selectedDate prop into Date object for initial view
  const [currentViewDate, setCurrentViewDate] = useState(() => {
    return selectedDate ? new Date(selectedDate + 'T00:00:00') : new Date();
  });

  const todayStr = useMemo(() => new Date().toISOString().split('T')[0], []);
  const scrollRef = useRef(null);

  // Sync current view with selectedDate when sheet opens, and manage animations
  useEffect(() => {
    if (isOpen) {
      setShouldRender(true);
      setIsClosing(false);
      setViewMode('calendar');
      if (selectedDate) {
        setCurrentViewDate(new Date(selectedDate + 'T00:00:00'));
      }
    } else if (shouldRender) {
      setIsClosing(true);
      const timer = setTimeout(() => {
        setShouldRender(false);
      }, 300); // matches closing animation duration (0.3s)
      return () => clearTimeout(timer);
    }
  }, [isOpen, selectedDate]);

  // Touch handling for swipe down to dismiss
  const touchStartY = useRef(0);
  const touchCurrentY = useRef(0);

  const handleTouchStart = (e) => {
    touchStartY.current = e.touches[0].clientY;
    touchCurrentY.current = e.touches[0].clientY;
  };

  const handleTouchMove = (e) => {
    touchCurrentY.current = e.touches[0].clientY;
  };

  const handleTouchEnd = () => {
    const diff = touchCurrentY.current - touchStartY.current;
    if (diff > 80) { // Swiped down by more than 80px
      handleClose();
    }
  };

  const handleClose = () => {
    onClose();
  };  // Navigate months
  const handlePrevMonth = () => {
    setCurrentViewDate(prev => {
      const d = new Date(prev);
      d.setMonth(d.getMonth() - 1);
      return d;
    });
  };

  const handleNextMonth = () => {
    setCurrentViewDate(prev => {
      const d = new Date(prev);
      d.setMonth(d.getMonth() + 1);
      return d;
    });
  };

  // Generate localized month names
  const localizedMonths = useMemo(() => {
    const localeStr = getLocaleStr(currentLang);
    const list = [];
    for (let m = 0; m < 12; m++) {
      const d = new Date(2026, m, 1);
      list.push({
        index: m,
        name: d.toLocaleDateString(localeStr, { month: 'long' })
      });
    }
    return list;
  }, [currentLang]);

  // Generate localized weekday labels (Su Mo Tu We Th Fr Sa)
  const localizedWeekdays = useMemo(() => {
    const localeStr = getLocaleStr(currentLang);
    const list = [];
    for (let i = 0; i < 7; i++) {
      // 2026-06-21 is a Sunday
      const d = new Date(2026, 5, 21 + i);
      const dayStr = d.toLocaleDateString(localeStr, { weekday: 'short' });
      list.push(currentLang === 'en' ? dayStr.slice(0, 2) : dayStr);
    }
    return list;
  }, [currentLang]);

  // Current month & year labels
  const viewMonthName = useMemo(() => {
    return localizedMonths[currentViewDate.getMonth()].name;
  }, [currentViewDate, localizedMonths]);

  const viewYear = currentViewDate.getFullYear();

  // Scroll active year into view in years list
  useEffect(() => {
    if (viewMode === 'years' && scrollRef.current) {
      const activeEl = scrollRef.current.querySelector('.picker-year-select-btn.is-active');
      if (activeEl) {
        activeEl.scrollIntoView({ block: 'center', behavior: 'instant' });
      }
    }
  }, [viewMode]);

  // Generate 6-row calendar grid
  const dateGrid = useMemo(() => {
    const year = currentViewDate.getFullYear();
    const month = currentViewDate.getMonth();
    
    const firstDayIndex = new Date(year, month, 1).getDay(); // Sunday is 0
    const totalDays = new Date(year, month + 1, 0).getDate();
    const prevMonthTotalDays = new Date(year, month, 0).getDate();
    
    const grid = [];
    
    // Padding from previous month
    for (let i = firstDayIndex - 1; i >= 0; i--) {
      const d = new Date(year, month - 1, prevMonthTotalDays - i);
      grid.push({
        date: d,
        isCurrentMonth: false,
        isoStr: d.toLocaleDateString('en-CA') // outputs YYYY-MM-DD
      });
    }
    
    // Days of current month
    for (let i = 1; i <= totalDays; i++) {
      const d = new Date(year, month, i);
      grid.push({
        date: d,
        isCurrentMonth: true,
        isoStr: d.toLocaleDateString('en-CA')
      });
    }
    
    // Padding from next month to complete 6 rows (42 cells)
    let nextDay = 1;
    while (grid.length < 42) {
      const d = new Date(year, month + 1, nextDay++);
      grid.push({
        date: d,
        isCurrentMonth: false,
        isoStr: d.toLocaleDateString('en-CA')
      });
    }
    
    return grid;
  }, [currentViewDate]);

  if (!shouldRender) return null;

  return (
    <>
      <div 
        className={`picker-overlay ${isClosing ? 'is-closing' : ''}`} 
        onClick={handleClose} 
        aria-hidden="true" 
      />
      <div 
        className={`picker-drawer ${isClosing ? 'is-closing' : ''}`}
        role="dialog"
        aria-modal="true"
        aria-label={t('calendar.selectDate')}
        onTouchStart={handleTouchStart}
        onTouchMove={handleTouchMove}
        onTouchEnd={handleTouchEnd}
      >
        <div className="drawer-handle" />
        
        {/* Navigation & Title Header */}
        <div className="picker-header">
          <button 
            className="picker-nav-btn" 
            onClick={handlePrevMonth}
            aria-label={t('calendar.prevMonth')}
            disabled={viewMode !== 'calendar'}
            style={{ opacity: viewMode === 'calendar' ? 1 : 0 }}
          >
            <ChevronLeft size={20} />
          </button>
          
          <div className="picker-title-btns">
            <button 
              className={`picker-title-btn ${viewMode === 'months' ? 'is-active' : ''}`}
              onClick={() => setViewMode(viewMode === 'months' ? 'calendar' : 'months')}
            >
              {viewMonthName}
            </button>
            <button 
              className={`picker-title-btn ${viewMode === 'years' ? 'is-active' : ''}`}
              onClick={() => setViewMode(viewMode === 'years' ? 'calendar' : 'years')}
            >
              {viewYear}
            </button>
          </div>

          <button 
            className="picker-nav-btn" 
            onClick={handleNextMonth}
            aria-label={t('calendar.nextMonth')}
            disabled={viewMode !== 'calendar'}
            style={{ opacity: viewMode === 'calendar' ? 1 : 0 }}
          >
            <ChevronRight size={20} />
          </button>
        </div>

        {/* View Switcher content */}
        {viewMode === 'calendar' && (
          <>
            {/* Weekdays */}
            <div className="picker-weekdays">
              {localizedWeekdays.map((day, idx) => (
                <div key={idx} className="picker-weekday">{day}</div>
              ))}
            </div>

            {/* Date Grid */}
            <div className="picker-grid">
              {dateGrid.map((day, idx) => {
                const isSelected = selectedDate === day.isoStr;
                const isToday = todayStr === day.isoStr;
                const isPast = day.isoStr < todayStr;
                
                return (
                  <div
                    key={idx}
                    className={`picker-day-cell ${!day.isCurrentMonth ? 'is-other-month' : ''} ${isSelected ? 'is-selected' : ''} ${isPast ? 'is-past' : ''}`}
                    onClick={() => {
                      onDateSelect(day.isoStr);
                      handleClose();
                    }}
                  >
                    <span className="picker-day-num-wrap">
                      {day.date.getDate()}
                    </span>
                    {isToday && !isSelected && <span className="picker-today-dot" />}
                  </div>
                );
              })}
            </div>
          </>
        )}

        {viewMode === 'months' && (
          <div className="picker-months-grid">
            {localizedMonths.map((m) => (
              <button
                key={m.index}
                className={`picker-month-select-btn ${currentViewDate.getMonth() === m.index ? 'is-active' : ''}`}
                onClick={() => {
                  setCurrentViewDate(prev => {
                    const d = new Date(prev);
                    d.setMonth(m.index);
                    return d;
                  });
                  setViewMode('calendar');
                }}
              >
                {m.name}
              </button>
            ))}
          </div>
        )}

        {viewMode === 'years' && (
          <div className="picker-years-list" ref={scrollRef}>
            {Array.from({ length: 11 }, (_, i) => 2020 + i).map((y) => (
              <button
                key={y}
                className={`picker-year-select-btn ${viewYear === y ? 'is-active' : ''}`}
                onClick={() => {
                  setCurrentViewDate(prev => {
                    const d = new Date(prev);
                    d.setFullYear(y);
                    return d;
                  });
                  setViewMode('calendar');
                }}
              >
                {y}
              </button>
            ))}
          </div>
        )}
      </div>
    </>
  );
};
