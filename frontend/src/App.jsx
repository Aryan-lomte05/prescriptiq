import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import * as idb from 'idb-keyval';
import { useAppState } from './hooks/useAppState';
import { InstallBanner } from './components/ui/InstallBanner';
import { Skeleton } from './components/ui/Skeleton';
import { MainLayout } from './components/layout/MainLayout';
import './App.css';

import {
  OnboardingScreen,
  HomeDashboard,
  SymptomIntake,
  PrescriptionScan,
  CorrectionScreen,
  TransparencyCard,
  CostDashboard,
  HistoryScreen,
  ScheduleScreen,
  ProfileVault,
  CaretakerAccess,
  KendraMap,
  ExportScreen
} from './screens';

function App() {
  const { onboardingDone, loading } = useAppState();

  useEffect(() => {
    const initTheme = async () => {
      const savedTheme = await idb.get('prescriptiq_theme_override');
      const theme = savedTheme || 'system';
      if (theme === 'system') {
        document.documentElement.removeAttribute('data-theme');
      } else {
        document.documentElement.setAttribute('data-theme', theme);
      }
    };
    initTheme();
  }, []);

  if (loading) return (
    <div style={{padding: 24}}>
      <Skeleton height="60px" style={{marginBottom: 24}} />
      <Skeleton height="200px" style={{marginBottom: 24}} />
      <Skeleton height="100px" />
    </div>
  );

  return (
    <div className="app-container">
      <BrowserRouter>
        <Routes>
          <Route path="/" element={onboardingDone ? <Navigate to="/home" /> : <OnboardingScreen />} />
          <Route element={<MainLayout />}>
            <Route path="/home" element={<HomeDashboard />} />
            <Route path="/intake" element={<SymptomIntake />} />
            <Route path="/scan" element={<PrescriptionScan />} />
            <Route path="/correction" element={<CorrectionScreen />} />
            <Route path="/card" element={<TransparencyCard />} />
            <Route path="/cost" element={<CostDashboard />} />
            <Route path="/history" element={<HistoryScreen />} />
            <Route path="/schedule" element={<ScheduleScreen />} />
            <Route path="/kendra" element={<KendraMap />} />
            <Route path="/export" element={<ExportScreen />} />
            <Route path="/profile" element={<ProfileVault />} />
            <Route path="/profile/caretaker" element={<CaretakerAccess />} />
          </Route>
        </Routes>
        <InstallBanner />
      </BrowserRouter>
    </div>
  );
}

export default App;
