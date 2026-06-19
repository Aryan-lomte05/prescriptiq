import * as idb from 'idb-keyval';

// IndexedDB storage keys
const KEYS = {
  HEALTH_PROFILE: 'prescriptiq_health_profile',
  HISTORY: 'prescriptiq_history',
  SCHEDULE: 'prescriptiq_schedule',
  ONBOARDING_DONE: 'prescriptiq_onboarding_done',
};

export const db = {
  // Health Profile
  getHealthProfile: async () => {
    const defaultProfile = {
      sensitivities: [],
      chronicConditions: [],
      currentMedicines: [],
      basicInfo: { name: '', age: '', gender: '' },
      emergencyContact: { name: '', phone: '' }
    };
    const data = await idb.get(KEYS.HEALTH_PROFILE);
    return data || defaultProfile;
  },
  saveHealthProfile: async (profile) => {
    await idb.set(KEYS.HEALTH_PROFILE, profile);
  },

  // History
  getHistory: async () => {
    const data = await idb.get(KEYS.HISTORY);
    return data || [];
  },
  addHistoryRecord: async (record) => {
    const current = await db.getHistory();
    // Add new record at the beginning
    const newRecord = { ...record, timestamp: Date.now() };
    await idb.set(KEYS.HISTORY, [newRecord, ...current]);
  },
  
  // Schedule
  getSchedule: async () => {
    const data = await idb.get(KEYS.SCHEDULE);
    return data || [];
  },
  saveSchedule: async (schedule) => {
    await idb.set(KEYS.SCHEDULE, schedule);
  },
  
  // Onboarding
  getOnboardingStatus: async () => {
    const data = await idb.get(KEYS.ONBOARDING_DONE);
    return !!data;
  },
  setOnboardingDone: async () => {
    await idb.set(KEYS.ONBOARDING_DONE, true);
  }
};
