import React, { useState } from "react";
import { Link } from "react-router-dom";
import api from "../api";
import { describeError } from "../errors";
import AuthShell from "../components/AuthShell";

export default function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const go = async (e) => {
    e.preventDefault();
    setBusy(true); setErr(""); setMsg("");
    try { setMsg((await api.post("/auth/password-reset/", { email: email.trim() })).data.detail); }
    catch (x) { setErr(describeError(x)); }
    finally { setBusy(false); }
  };

  return (
    <AuthShell eyebrow="ACCOUNT RECOVERY" heading="Let's get you back in." text="Enter the email you registered with and we will send you a link to choose a new password.">
      <form onSubmit={go}>
        <h2>Reset your password</h2>
        {msg && <div className="success">{msg}</div>}
        {err && <div className="error">{err}</div>}
        <label>Email<input required type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <button className="primary wide" disabled={busy}>{busy ? "Sending…" : "Send reset link"}</button>
        <p className="switch"><Link to="/login">Back to sign in</Link></p>
      </form>
    </AuthShell>
  );
}