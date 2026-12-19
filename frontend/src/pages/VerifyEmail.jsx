import React, { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api from "../api";
import { describeError } from "../errors";
import AuthShell from "../components/AuthShell";

export default function VerifyEmail() {
  const token = useSearchParams()[0].get("token");
  const [state, setState] = useState({ status: token ? "working" : "error", message: token ? "" : "This verification link is incomplete." });
  const started = useRef(false);

  useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    api.post("/auth/verify-email/", { token })
      .then((r) => setState({ status: "ok", message: r.data.detail }))
      .catch((e) => setState({ status: "error", message: describeError(e, "This link is invalid or has expired.") }));
  }, [token]);

  return (
    <AuthShell eyebrow="EMAIL VERIFICATION" heading="Confirming your email." text="This only takes a moment.">
      <div className="stack">
        <h2>Email verification</h2>
        {state.status === "working" && <p>Verifying your email…</p>}
        {state.status === "ok" && <div className="success">{state.message} You can now generate documents with AI.</div>}
        {state.status === "error" && <div className="error">{state.message} Sign in and use "Resend email" to get a fresh link.</div>}
        <Link className="primary" to="/">Continue to your workspace</Link>
      </div>
    </AuthShell>
  );
}