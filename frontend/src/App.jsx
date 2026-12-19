import React from "react";
import { Routes, Route, Navigate, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./AuthContext";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Register from "./pages/Register";
import ForgotPassword from "./pages/ForgotPassword";
import ResetPassword from "./pages/ResetPassword";
import VerifyEmail from "./pages/VerifyEmail";
import Landing from "./pages/Landing";
import Dashboard from "./pages/Dashboard";
import Profile from "./pages/Profile";
import Builder from "./pages/Builder";
import Documents from "./pages/Documents";
import Jobs from "./pages/Jobs";
import Editor from "./pages/Editor";
import Subscription from "./pages/Subscription";
import Account from "./pages/Account";

function Guard({ children }) {
  const location = useLocation();
  // Remember where the visitor was going so sign-in can send them straight there.
  return useAuth().user ? children : <Navigate to="/login" replace state={{ from: location }} />;
}

function RoutesApp() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/verify-email" element={<VerifyEmail />} />
      <Route element={<Guard><Layout /></Guard>}>
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="profile" element={<Profile />} />
        <Route path="jobs" element={<Jobs />} />
        <Route path="builder" element={<Builder />} />
        <Route path="documents" element={<Documents />} />
        <Route path="documents/:kind/:id" element={<Editor />} />
        <Route path="subscription" element={<Subscription />} />
        <Route path="account" element={<Account />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return <AuthProvider><RoutesApp /></AuthProvider>;
}