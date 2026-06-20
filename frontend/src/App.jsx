import React, { useEffect, lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import * as idb from 'idb-keyval';
import { AppStateProvider, useAppState } from './hooks/useAppState';
import { InstallBanner } from './components/ui/InstallBanner';
import { Skeleton } from './components/ui/Skeleton';
import { MainLayout } from './components/layout/MainLayout';
import './App.css';

const OnboardingScreen = lazy(() => import('./screens/OnboardingScreen').then(m => ({ default: m.OnboardingScreen })));
const HomeDashboard = lazy(() => import('./screens/HomeDashboard').then(m => ({ default: m.HomeDashboard })));
const SymptomIntake = lazy(() => import('./screens/SymptomIntake').then(m => ({ default: m.SymptomIntake })));
const PrescriptionScan = lazy(() => import('./screens/PrescriptionScan').then(m => ({ default: m.PrescriptionScan })));
const CorrectionScreen = lazy(() => import('./screens/CorrectionScreen').then(m => ({ default: m.CorrectionScreen })));
const TransparencyCard = lazy(() => import('./screens/TransparencyCard').then(m => ({ default: m.TransparencyCard })));
const CostDashboard = lazy(() => import('./screens/CostDashboard').then(m => ({ default: m.CostDashboard })));
const HistoryScreen = lazy(() => import('./screens/HistoryScreen').then(m => ({ default: m.HistoryScreen })));
const ScheduleScreen = lazy(() => import('./screens/ScheduleScreen').then(m => ({ default: m.ScheduleScreen })));
const ProfileVault = lazy(() => import('./screens/ProfileVault').then(m => ({ default: m.ProfileVault })));
const CaretakerAccess = lazy(() => import('./screens/CaretakerAccess').then(m => ({ default: m.CaretakerAccess })));
const KendraMap = lazy(() => import('./screens/KendraMap').then(m => ({ default: m.KendraMap })));
const ExportScreen = lazy(() => import('./screens/ExportScreen').then(m => ({ default: m.ExportScreen })));
const DiagnosticsScreen = lazy(() => import('./screens/DiagnosticsScreen').then(m => ({ default: m.DiagnosticsScreen })));
const NotFoundScreen = lazy(() => import('./screens/NotFoundScreen').then(m => ({ default: m.NotFoundScreen })));

const LoadingFallback = () => (
  <div style={{padding: 24}}>
    <Skeleton height="60px" style={{marginBottom: 24}} />
    <Skeleton height="200px" style={{marginBottom: 24}} />
    <Skeleton height="100px" />
  </div>
);

function AppContent() {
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
        <Suspense fallback={<LoadingFallback />}>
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
              <Route path="/diagnostics" element={<DiagnosticsScreen />} />
            </Route>
            <Route path="*" element={<NotFoundScreen />} />
          </Routes>
        </Suspense>
        <InstallBanner />
      </BrowserRouter>
    </div>
  );
}

function App() {
  return (
    <AppStateProvider>
      <AppContent />
    </AppStateProvider>
  );
}

export default App;
