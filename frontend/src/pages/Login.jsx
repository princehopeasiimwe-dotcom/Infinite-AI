import React, { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import { describeError } from "../errors";
import AuthShell from "../components/AuthShell";
import PasswordInput from "../components/PasswordInput";

export default function Login() {
  const { login, user } = useAuth();
  const nav = useNavigate();
  const location = useLocation();
  const notice = location.state?.message;
  const from = location.state?.from;
  const dest = from?.pathname ? `${from.pathname}${from.search || ""}` : "/dashboard";
  const [f, setF] = useState({ username: "", password: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to={dest} replace />;

  const go = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try { await login(f.username.trim(), f.password); nav(dest); }
    catch (x) { setErr(x.response?.status === 401 ? "Incorrect username or password." : describeError(x, "Sign in failed.")); }
    finally { setBusy(false); }
  };

  return (
    <AuthShell>
      <form onSubmit={go}>
        <h2>Welcome back</h2>
        <p>Sign in to continue to your workspace.</p>
        {notice && <div className="success">{notice}</div>}
        {err && <div className="error">{err}</div>}
        <label>Username<input required autoComplete="username" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></label>
        <label>Password<PasswordInput required autoComplete="current-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></label>
        <button className="primary wide" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="switch"><Link to="/forgot-password">Forgot your password?</Link></p>
        <p className="switch">New here? <Link to="/register" state={location.state}>Create an account</Link></p>
      </form>
    </AuthShell>
  );
}