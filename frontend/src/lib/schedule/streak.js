/**
 * PrescriptIQ — Streak Calculator
 * Computes consecutive days where all scheduled doses were taken.
 */

/**
 * Calculate the current streak based on dose records stored in IndexedDB.
 * @param {string[]} takenIds - Array of "medicineName-timeSlot-isoDate" strings
 * @param {Object[]} schedule - Array of schedule entries from IndexedDB
 * @returns {number} Streak count (consecutive days with all doses taken)
 */
export function calculateStreak(takenIds, schedule) {
  if (!takenIds || takenIds.length === 0 || !schedule || schedule.length === 0) return 0;

  const takenSet = new Set(takenIds);
  let streak = 0;
  const today = new Date();

  // Check backwards from yesterday (today is in-progress)
  for (let daysBack = 1; daysBack <= 365; daysBack++) {
    const checkDate = new Date(today);
    checkDate.setDate(today.getDate() - daysBack);
    const isoDate = checkDate.toISOString().split('T')[0];

    // Get doses scheduled on this day
    const dayDoses = schedule.filter(s => {
      if (!s.start_date || !s.end_date) return true;
      return s.start_date <= isoDate && s.end_date >= isoDate;
    });

    if (dayDoses.length === 0) {
      // No doses scheduled on this day — don't break streak, skip
      continue;
    }

    // Check if all doses on this day were taken
    const allTaken = dayDoses.every(dose => {
      const id = `${dose.medicine_name}-${dose.time_of_day}-${isoDate}`;
      return takenSet.has(id);
    });

    if (allTaken) {
      streak++;
    } else {
      break; // Streak broken
    }
  }

  return streak;
}

/**
 * Get a human-friendly streak message.
 * @param {number} streak
 * @returns {string}
 */
export function getStreakLabel(streak) {
  if (streak === 0) return 'Start your streak today';
  if (streak === 1) return '1-day streak 🔥';
  if (streak >= 7) return `${streak}-day streak 🔥🔥`;
  return `${streak}-day streak 🔥`;
}
