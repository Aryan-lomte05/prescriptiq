/**
 * Adherence Calculation Utility for PrescriptIQ
 * Computes daily adherence status and streak counts from schedule and logs.
 * 
 * TODO: pa, gu, bn, ta, te currently fall back to English strings. 
 * Full translations needed before these are demo-ready in their own language.
 */

export function calculateAdherenceState(dateStr, schedule, takenDoses = []) {
  const todayStr = new Date().toISOString().split('T')[0];
  
  // Filter scheduled doses for this specific date
  const dayDoses = schedule.filter(s => {
    if (!s.start_date || !s.end_date) return false;
    return s.start_date <= dateStr && s.end_date >= dateStr;
  });

  // If no doses scheduled, it's a rest day/empty day (hollow grey, State 3)
  if (dayDoses.length === 0) {
    return 'empty'; 
  }

  // Check taken status for each scheduled dose
  const totalDoses = dayDoses.length;
  const takenCount = dayDoses.filter(dose => {
    const id = `${dose.medicine_name}-${dose.time_of_day}-${dateStr}`;
    return takenDoses.includes(id);
  }).length;

  if (takenCount === totalDoses) {
    return 'adherent'; // State 1: Solid teal (full adherence)
  }

  // If strictly in the past, any untaken dose is State 2: Hollow amber
  // (Internal state: overdue; User-facing tooltip: "Not marked as taken")
  if (dateStr < todayStr) {
    return 'overdue'; 
  }

  // For today or future, untaken doses are State 3: Hollow grey (pending)
  return 'pending'; 
}

/**
 * Calculates the current consecutive taken streak in days.
 * Traverses backwards from today.
 */
export function calculateStreak(schedule, takenDoses = []) {
  let streak = 0;
  const today = new Date();
  
  const todayStr = today.toISOString().split('T')[0];
  const todayState = calculateAdherenceState(todayStr, schedule, takenDoses);
  
  let checkDate = new Date();
  
  // If today is fully adherent or has no doses scheduled, start streak counting from today.
  // Otherwise, start checking from yesterday.
  if (todayState === 'adherent' || todayState === 'empty') {
    // start from today
  } else {
    checkDate.setDate(checkDate.getDate() - 1);
  }

  // Safeguard loop
  for (let i = 0; i < 365; i++) {
    const checkDateStr = checkDate.toISOString().split('T')[0];
    const state = calculateAdherenceState(checkDateStr, schedule, takenDoses);
    
    if (state === 'adherent') {
      streak++;
    } else if (state === 'empty') {
      // Rest days do not increment streak, but do not break it either.
    } else {
      // Any overdue or pending past days break the streak.
      break;
    }
    
    checkDate.setDate(checkDate.getDate() - 1);
  }
  
  return streak;
}
