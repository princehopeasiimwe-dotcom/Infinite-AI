import React, { useEffect, useState } from "react";
import api from "../api";
import { describeError } from "../errors";

// Shown on every page until the email address is verified.
export default function VerifyBanner() {
  const [account, setAccount] = useState(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.get("/account/").then((r) => setAccount(r.data)).catch(() => {}); }, []);

  const resend = async () => {
    setBusy(true);
    try { setMsg((await api.post("/auth/resend-verification/")).data.detail); }
    catch (e) { setMsg(describeError(e)); }
    finally { setBusy(false); }
  };

  if (!account || account.email_verified) return null;
  return (
    <div className="banner">
      <span>Your email address ({account.email}) is not verified yet. Verify it to generate documents with AI.</span>
      <button className="secondary small" disabled={busy} onClick={resend}>Resend email</button>
      {msg && <em>{msg}</em>}
    </div>
  );
}