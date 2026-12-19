import React, { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext";
import { describeError } from "../errors";
import AuthShell from "../components/AuthShell";
import PasswordInput from "../components/PasswordInput";

export default function Register() {
  const { register, user } = useAuth();
  const nav = useNavigate();
  const location = useLocation();
  const [f, setF] = useState({ full_name: "", username: "", email: "", password: "" });
  const [terms, setTerms] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/dashboard" replace />;
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const go = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try { await register({ ...f, username: f.username.trim(), email: f.email.trim(), accept_terms: terms }); nav("/profile"); }
    catch (x) { setErr(describeError(x, "Registration failed. Please check your details.")); }
    finally { setBusy(false); }
  };

  return (
    <AuthShell eyebrow="START BUILDING YOUR CAREER STORY" heading="Your experience deserves to stand out." text="One profile. Multiple tailored CVs. Better-prepared applications.">
      <form onSubmit={go}>
        <h2>Create your account</h2>
        <p>Start with your basic details. We will email you a link to verify your address.</p>
        {err && <div className="error">{err}</div>}
        <label>Full name<input required autoComplete="name" value={f.full_name} onChange={set("full_name")} /></label>
        <label>Username<input required autoComplete="username" value={f.username} onChange={set("username")} /></label>
        <label>Email<input required type="email" autoComplete="email" value={f.email} onChange={set("email")} /></label>
        <label>Password<PasswordInput required minLength="8" autoComplete="new-password" value={f.password} onChange={set("password")} />
          <span className="muted">At least 8 characters. Avoid common passwords and anything similar to your name or email.</span>
        </label>
        <label className="check"><input type="checkbox" required checked={terms} onChange={(e) => setTerms(e.target.checked)} />
          <span>I agree to the terms of use and privacy policy, and that my profile data is processed to create my documents.</span>
        </label>
        <button className="primary wide" disabled={busy}>{busy ? "Creating account…" : "Create account"}</button>
        <p className="switch">Already registered? <Link to="/login" state={location.state}>Sign in</Link></p>
      </form>
    </AuthShell>
  );
}