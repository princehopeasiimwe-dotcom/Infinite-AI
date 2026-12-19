import React, { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import api from "../api";
import { describeError } from "../errors";
import AuthShell from "../components/AuthShell";
import PasswordInput from "../components/PasswordInput";

export default function ResetPassword() {
  const [params] = useSearchParams();
  const uid = params.get("uid"), token = params.get("token");
  const nav = useNavigate();
  const [pw, setPw] = useState({ a: "", b: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const go = async (e) => {
    e.preventDefault();
    if (pw.a !== pw.b) return setErr("The two passwords do not match.");
    setBusy(true); setErr("");
    try {
      const { data } = await api.post("/auth/password-reset/confirm/", { uid, token, password: pw.a });
      nav("/login", { state: { message: data.detail } });
    } catch (x) { setErr(describeError(x)); }
    finally { setBusy(false); }
  };

  return (
    <AuthShell eyebrow="ACCOUNT RECOVERY" heading="Choose a new password." text="Pick something you have not used elsewhere.">
      <form onSubmit={go}>
        <h2>New password</h2>
        {(!uid || !token) && <div className="error">This reset link is incomplete. Please request a new one.</div>}
        {err && <div className="error">{err}</div>}
        <label>New password<PasswordInput required minLength="8" autoComplete="new-password" value={pw.a} onChange={(e) => setPw({ ...pw, a: e.target.value })} /></label>
        <label>Repeat new password<PasswordInput required minLength="8" autoComplete="new-password" value={pw.b} onChange={(e) => setPw({ ...pw, b: e.target.value })} /></label>
        <button className="primary wide" disabled={busy || !uid || !token}>{busy ? "Saving…" : "Save new password"}</button>
        <p className="switch"><Link to="/forgot-password">Request a new link</Link></p>
      </form>
    </AuthShell>
  );
}