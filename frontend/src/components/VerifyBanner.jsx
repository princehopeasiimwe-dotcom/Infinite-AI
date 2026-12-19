import React, { useEffect, useState } from "react";
import api from "../api";
import { describeError } from "../errors";

// Shown until the email address is verified, but only if the server requires it.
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

  // Only nag when verification actually blocks AI generation on this server.
  if (!account || account.email_verified || !account.verification_required) return null;
  return (
    <div className="banner">
      <span>Your email address ({account.email}) is not verified yet. Verify it to generate documents with AI.</span>
      <button className="secondary small" disabled={busy} onClick={resend}>Resend email</button>
      {msg && <em>{msg}</em>}
    </div>
  );
}