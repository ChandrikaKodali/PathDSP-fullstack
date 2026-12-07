import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import ProtectedRoute from "./components/ProtectedRoute";
import AppLayout from "./layouts/AppLayout";
import LandingPage from "./pages/LandingPage";
import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import ForgotPasswordPage from "./pages/ForgotPasswordPage";
import DashboardPage from "./pages/DashboardPage";
import PredictPage from "./pages/PredictPage";
import PredictionResultPage from "./pages/PredictionResultPage";
import HistoryPage from "./pages/HistoryPage";
import DrugsPage from "./pages/DrugsPage";
import DrugDetailPage from "./pages/DrugDetailPage";
import CellLinesPage from "./pages/CellLinesPage";
import CellLineDetailPage from "./pages/CellLineDetailPage";
import PathwaysPage from "./pages/PathwaysPage";
import ExplainabilityPage from "./pages/ExplainabilityPage";
import PerformancePage from "./pages/PerformancePage";
import DatasetsPage from "./pages/DatasetsPage";
import ProfilePage from "./pages/ProfilePage";
import SettingsPage from "./pages/SettingsPage";

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LoginPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />

          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/predict" element={<PredictPage />} />
            <Route path="/predictions/:predictionId" element={<PredictionResultPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/drugs" element={<DrugsPage />} />
            <Route path="/drugs/:drugId" element={<DrugDetailPage />} />
            <Route path="/cell-lines" element={<CellLinesPage />} />
            <Route path="/cell-lines/:cellLineId" element={<CellLineDetailPage />} />
            <Route path="/pathways" element={<PathwaysPage />} />
            <Route path="/explainability" element={<ExplainabilityPage />} />
            <Route path="/performance" element={<PerformancePage />} />
            <Route path="/datasets" element={<DatasetsPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
