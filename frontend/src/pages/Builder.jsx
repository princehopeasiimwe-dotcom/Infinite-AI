import React, { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { Sparkles } from "lucide-react";
import api from "../api";
import { describeError, errorCode } from "../errors";

export default function Builder() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [type, setType] = useState(params.get("type") === "letter" ? "letter" : "cv");
  const [f, setF] = useState({ target_role: "", target_company: "", company: "", job_description: "", template_slug: "modern", cv_id: "" });
  const [templates, setTemplates] = useState([]);
  const [cvs, setCvs] = useState([]);
  const [usage, setUsage] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [needsVerify, setNeedsVerify] = useState(false);
  const [info, setInfo] = useState("");

  const loadUsage = () => api.get("/dashboard/").then((r) => setUsage(r.data.ai_usage)).catch(() => {});
  useEffect(() => {
    api.get("/templates/").then((r) => setTemplates(r.data)).catch(() => {});
    api.get("/cvs/").then((r) => setCvs(r.data)).catch(() => {});
    loadUsage();
  }, []);

  const switchType = (t) => { setType(t); setErr(""); setNeedsVerify(false); };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr(""); setInfo(""); setNeedsVerify(false);
    try {
      const body = type === "cv"
        ? { target_role: f.target_role, target_company: f.target_company, job_description: f.job_description, template_slug: f.template_slug }
        : { target_role: f.target_role, company: f.company, job_description: f.job_description, ...(f.cv_id ? { cv_id: f.cv_id } : {}) };
      const { data } = await api.post(type === "cv" ? "/ai/generate-cv/" : "/ai/generate-letter/", body);
      nav(`/documents/${type}/${data.id}`);
    } catch (x) {
      setErr(describeError(x, "Generation failed. Complete your profile and try again."));
      setNeedsVerify(errorCode(x) === "email_not_verified");
      loadUsage();
    } finally { setBusy(false); }
  };

  const resend = async () => {
    try { setInfo((await api.post("/auth/resend-verification/")).data.detail); } catch (x) { setInfo(describeError(x)); }
  };

  const outOfCredits = usage && usage.remaining <= 0;
  return (
    <>
      <div className="title-row"><div><small>AI-ASSISTED DOCUMENT STUDIO</small><h1>Create a document</h1><p>Use your saved profile and tailor each application to the opportunity.</p></div></div>
      <div className="tabs">
        <button type="button" className={type === "cv" ? "chosen" : ""} onClick={() => switchType("cv")}>Create CV</button>
        <button type="button" className={type === "letter" ? "chosen" : ""} onClick={() => switchType("letter")}>Application letter</button>
      </div>
      <form className="panel builder" onSubmit={submit}>
        <h2>{type === "cv" ? "Tailor your CV" : "Generate an application letter"}</h2>
        <p>Tell us about the opportunity. The AI will use your career profile.</p>
        {usage && <p className="muted">AI generations left this month: <b>{usage.remaining}</b> of {usage.limit}.</p>}
        {err && <div className="error">{err}{needsVerify && <> <button type="button" className="secondary small" onClick={resend}>Resend verification email</button></>}</div>}
        {info && <div className="success">{info}</div>}
        <div className="grid">
          <label className="full">Target job title<input required maxLength="150" value={f.target_role} onChange={(e) => setF({ ...f, target_role: e.target.value })} placeholder="e.g. Graduate Trainee, Software Developer" /></label>
          <label>{type === "cv" ? "Target company" : "Company / employer"}
            <input maxLength="150" value={type === "cv" ? f.target_company : f.company} onChange={(e) => setF({ ...f, [type === "cv" ? "target_company" : "company"]: e.target.value })} />
          </label>
          {type === "cv" && (
            <label>CV template
              <select value={f.template_slug} onChange={(e) => setF({ ...f, template_slug: e.target.value })}>
                {templates.map((t) => <option key={t.id} value={t.slug}>{t.name}</option>)}
              </select>
            </label>
          )}
          {type === "letter" && (
            <label>Base it on a CV (optional)
              <select value={f.cv_id} onChange={(e) => setF({ ...f, cv_id: e.target.value })}>
                <option value="">None, use my profile</option>
                {cvs.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
              </select>
            </label>
          )}
          <label className="full">Job advertisement / description (optional)
            <textarea rows="7" maxLength="12000" value={f.job_description} onChange={(e) => setF({ ...f, job_description: e.target.value })} placeholder="Paste the job advert here to tailor your document." />
          </label>
        </div>
        <div className="notice">AI improves wording and prioritizes relevant information. It must not invent qualifications or experience. You can review and edit the result before downloading.</div>
        <button disabled={busy || outOfCredits} className="primary wide">{busy ? "Generating… this can take up to a minute" : `Generate ${type === "cv" ? "CV" : "application letter"}`} <Sparkles size={16} /></button>
      </form>
    </>
  );
}