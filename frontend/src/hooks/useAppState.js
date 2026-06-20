import React, { createContext, useContext, useState, useEffect } from 'react';
import { db } from '../lib/db';

const AppStateContext = createContext(null);

export function AppStateProvider({ children }) {
  const [profile, setProfile] = useState(null);
  const [history, setHistory] = useState([]);
  const [schedule, setScheduleState] = useState([]);
  const [onboardingDone, setOnboardingDone] = useState(null); // null means loading
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    const [p, h, s, o] = await Promise.all([
      db.getHealthProfile(),
      db.getHistory(),
      db.getSchedule(),
      db.getOnboardingStatus()
    ]);
    setProfile(p);
    setHistory(h || []);
    setScheduleState(s || []);
    setOnboardingDone(o);
    setLoading(false);
  };

  useEffect(() => {
    loadData();
  }, []);

  const updateProfile = async (newProfile) => {
    await db.saveHealthProfile(newProfile);
    setProfile(newProfile);
  };

  const addHistory = async (record) => {
    await db.addHistoryRecord(record);
    const h = await db.getHistory();
    setHistory(h);
  };

  const setHistoryList = async (h) => {
    setHistory(h);
  };

  const setSchedule = async (newSchedule) => {
    await db.saveSchedule(newSchedule);
    setScheduleState(newSchedule);
  };

  const completeOnboarding = async () => {
    await db.setOnboardingDone();
    setOnboardingDone(true);
  };

  const value = {
    profile,
    updateProfile,
    history,
    addHistory,
    setHistory: setHistoryList,
    schedule,
    setSchedule,
    onboardingDone,
    completeOnboarding,
    loading,
    refresh: loadData
  };

  return React.createElement(
    AppStateContext.Provider,
    { value: value },
    children
  );
}

export function useAppState() {
  const context = useContext(AppStateContext);
  if (!context) {
    throw new Error('useAppState must be used within AppStateProvider');
  }
  return context;
}
