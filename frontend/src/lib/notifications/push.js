/**
 * PrescriptIQ — Push Notification Service
 * setTimeout-based reminders (works after PWA install, across sessions).
 * Permission is requested exactly ONCE, after the patient's first successful scan.
 */

const PERMISSION_ASKED_KEY = 'prescriptiq_notification_permission_asked';

/**
 * Request notification permission — call only after first scan.
 * Returns true if granted.
 */
export async function requestNotificationPermission() {
  if (!('Notification' in window)) return false;
  if (Notification.permission === 'granted') return true;
  if (Notification.permission === 'denied') return false;

  // Guard: only ask once
  if (localStorage.getItem(PERMISSION_ASKED_KEY)) return false;
  localStorage.setItem(PERMISSION_ASKED_KEY, '1');

  const permission = await Notification.requestPermission();
  return permission === 'granted';
}

/**
 * Schedule a dose reminder at a specific time.
 * @param {string} medicineName
 * @param {string} dosage
 * @param {string|null} foodInstruction
 * @param {Date} scheduledTime
 */
export function scheduleReminder(medicineName, dosage, foodInstruction, scheduledTime) {
  const now = new Date();
  const delay = scheduledTime.getTime() - now.getTime();
  if (delay <= 0) return;

  setTimeout(() => {
    if (Notification.permission !== 'granted') return;
    new Notification(`Time for ${medicineName}`, {
      body: `${dosage}${foodInstruction ? ' · ' + foodInstruction : ''}`,
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      tag: `med-${medicineName}-${scheduledTime.getTime()}`,
      renotify: false,
      silent: false,
    });
    if (navigator.vibrate) navigator.vibrate([100, 50, 100]);
  }, delay);
}

/**
 * Schedule a refill alert 2 days before the course end date.
 * @param {string} medicineName
 * @param {Date} courseEndDate
 * @param {string} kendraName
 */
export function scheduleRefillAlert(medicineName, courseEndDate, kendraName = 'a Jan Aushadhi Kendra') {
  const alertDate = new Date(courseEndDate);
  alertDate.setDate(alertDate.getDate() - 2);

  const delay = alertDate.getTime() - Date.now();
  if (delay <= 0) return;

  setTimeout(() => {
    if (Notification.permission !== 'granted') return;
    new Notification(`${medicineName} — refill in 2 days`, {
      body: `Generic equivalent available at ${kendraName}. Jan Aushadhi Helpline: 1800-180-8080`,
      icon: '/icons/icon-192.png',
      tag: `refill-${medicineName}`,
    });
  }, delay);
}

/**
 * Schedule reminders for an entire dose entry from the schedule store.
 * Wires both reminder + refill alert.
 * @param {Object} doseEntry - from IndexedDB schedule
 */
export function wireScheduleEntryNotifications(doseEntry) {
  const timeMap = { morning: 9, afternoon: 13, evening: 20, bedtime: 22, night: 22 };
  const hour = timeMap[doseEntry.time_of_day] ?? 9;

  const today = new Date();
  const scheduledTime = new Date(today);
  scheduledTime.setHours(hour, 0, 0, 0);

  scheduleReminder(
    doseEntry.medicine_name,
    doseEntry.dosage || '1 dose',
    doseEntry.food_instruction || null,
    scheduledTime
  );

  if (doseEntry.end_date) {
    const endDate = new Date(doseEntry.end_date);
    scheduleRefillAlert(doseEntry.medicine_name, endDate, doseEntry.kendra_name || undefined);
  }
}
