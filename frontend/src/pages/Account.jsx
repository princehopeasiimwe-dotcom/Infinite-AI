import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../api";
import { describeError } from "../errors";
import { downloadFile } from "../lib/download";
import { useAuth } from "../AuthContext";
import PasswordInput from "../components/PasswordInput";

export default function Account() {
  const { logout } = useAuth();
  const nav = useNavigate();
  const [account, setAccount] = useState(null);
  const [pw, setPw] = useState({ old_password: "", new_password: "", again: "" });
  const [pwMsg, setPwMsg] = useState(null);
  const [dataMsg, setDataMsg] = useState("");
  const [delPw, setDelPw] = useState("");
  const [delErr, setDelErr] = useState("");

  useEffect(() => { api.get("/account/").then((r) => setAccount(r.data)).catch(() => {}); }, []);

  const changePassword = async (e) => {
    e.preventDefault();
    if (pw.new_password !== pw.again) return setPwMsg({ ok: false, text: "The new passwords do not match." });
    try {
      await api.post("/account/change-password/", { old_password: pw.old_password, new_password: pw.new_password });
      setPwMsg({ ok: true, text: "Password changed. Signing you out so you can sign in again…" });
      setTimeout(() => { logout(); nav("/login", { state: { message: "Password changed. Please sign in with your new password." } }); }, 1500);
    } catch (x) { setPwMsg({ ok: false, text: describeError(x) }); }
  };

  const deleteAccount = async (e) => {
    e.preventDefault();
    if (!confirm("This permanently deletes your account, profile, CVs and letters. This cannot be undone. Continue?")) return;
    try {
      await api.delete("/account/", { data: { password: delPw } });
      logout();
      nav("/login", { state: { message: "Your account has been deleted." } });
    } catch (x) { setDelErr(describeError(x)); }
  };

  return (
    <>
      <div className="title-row"><div><small>SETTINGS</small><h1>Your account</h1>{account && <p>{account.username} · {account.email} · {account.email_verified ? "email verified" : "email not verified"}</p>}</div></div>

      <section className="panel">
        <h2>Change password</h2>
        {pwMsg && <div className={pwMsg.ok ? "success" : "error"}>{pwMsg.text}</div>}
        <form className="stack" onSubmit={changePassword}>
          <label>Current password<PasswordInput required autoComplete="current-password" value={pw.old_password} onChange={(e) => setPw({ ...pw, old_password: e.target.value })} /></label>
          <label>New password<PasswordInput required minLength="8" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></label>
          <label>Repeat new password<PasswordInput required minLength="8" autoComplete="new-password" value={pw.again} onChange={(e) => setPw({ ...pw, again: e.target.value })} /></label>
          <button className="primary">Change password</button>
        </form>
      </section>

      <section className="panel">
        <h2>Your data</h2>
        <p className="muted">Download everything we hold about you (profile, CVs, letters, subscription) as a file.</p>
        {dataMsg && <div className="error">{dataMsg}</div>}
        <button className="secondary" onClick={() => { setDataMsg(""); downloadFile("/account/export/", "infinite-ai-my-data.json").catch((e) => setDataMsg(e.message)); }}>Download my data</button>
      </section>

      <section className="panel danger-zone">
        <h2>Delete account</h2>
        <p className="muted">Permanently removes your account and all of your documents.</p>
        {delErr && <div className="error">{delErr}</div>}
        <form className="stack" onSubmit={deleteAccount}>
          <label>Confirm with your password<PasswordInput required autoComplete="current-password" value={delPw} onChange={(e) => setDelPw(e.target.value)} /></label>
          <button className="primary danger">Delete my account</button>
        </form>
      </section>
    </>
  );
}