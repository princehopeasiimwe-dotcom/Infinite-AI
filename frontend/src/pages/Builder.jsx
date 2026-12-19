import React, { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { Camera, ImageUp, Sparkles } from "lucide-react";
import api from "../api";
import { describeError, errorCode } from "../errors";
import { shrinkImage } from "../lib/image";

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
  const [reading, setReading] = useState(false);
  const [advertMsg, setAdvertMsg] = useState("");
  const [preview, setPreview] = useState("");
  const highlightAdvert = params.get("advert") === "1";
  const jobId = params.get("job");
  const [fromJob, setFromJob] = useState(null);

  const loadUsage = () => api.get("/dashboard/").then((r) => setUsage(r.data.ai_usage)).catch(() => {});
  useEffect(() => {
    api.get("/templates/").then((r) => setTemplates(r.data)).catch(() => {});
    api.get("/cvs/").then((r) => setCvs(r.data)).catch(() => {});
    loadUsage();
  }, []);

  // Arrived from "Jobs for you": fill in the job so the document is tailored to it.
  useEffect(() => {
    if (!jobId) return;
    api.get(`/jobs/${jobId}/`).then(({ data }) => {
      setFromJob({ title: data.title, url: data.url, source: data.source_label });
      setF((prev) => ({ ...prev, target_role: data.title, target_company: data.company || "", company: data.company || "",
        job_description: (data.description || "").slice(0, 12000) }));
    }).catch((e) => setErr(describeError(e, "That job could not be loaded. It may have closed.")));
  }, [jobId]);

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

  // Photo or flyer of a job advert -> the job fields, for the user to check and edit before generating.
  const readAdvert = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // lets the same photo be chosen again
    if (!file) return;
    setReading(true); setErr(""); setInfo(""); setAdvertMsg(""); setNeedsVerify(false);
    try {
      const small = await shrinkImage(file);
      setPreview((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(small); });
      const fd = new FormData();
      fd.append("image", small, small.name || "advert.jpg");
      const { data } = await api.post("/ai/read-advert/", fd, { timeout: 120000 });
      setF((prev) => ({
        ...prev,
        target_role: data.job_title || prev.target_role,
        target_company: data.company || prev.target_company,
        company: data.company || prev.company,
        job_description: data.description || prev.job_description,
      }));
      setAdvertMsg(data.ai_notice || "Advert read. Please check the details below and fix anything that is wrong before generating.");
    } catch (x) {
      setErr(describeError(x, "Could not read that image. Try a clearer photo, or paste the advert text instead."));
      setNeedsVerify(errorCode(x) === "email_not_verified");
    } finally { setReading(false); }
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
        {fromJob && <div className="success">Filled in from the job: <b>{fromJob.title}</b> ({fromJob.source}). <a className="link" href={fromJob.url} target="_blank" rel="noopener noreferrer">View original</a>. Check the details below, then generate.</div>}
        {err && <div className="error">{err}{needsVerify && <> <button type="button" className="secondary small" onClick={resend}>Resend verification email</button></>}</div>}
        {info && <div className="success">{info}</div>}
        <div className={`advert${highlightAdvert ? " focus" : ""}`}>
          <h3>Have the advert as a photo or flyer?</h3>
          <p className="muted">Take a clear photo of the notice, or upload an image of the flyer. We will fill in the job for you.</p>
          <div className="row">
            <label className="secondary btn-file" style={{ margin: 0 }}>
              <Camera size={16} /> {reading ? "Reading…" : "Take a photo"}
              <input type="file" accept="image/*" capture="environment" disabled={reading} onChange={readAdvert} />
            </label>
            <label className="secondary btn-file" style={{ margin: 0 }}>
              <ImageUp size={16} /> Upload an image
              <input type="file" accept="image/jpeg,image/png,image/webp" disabled={reading} onChange={readAdvert} />
            </label>
            {preview && <img src={preview} alt="Advert you chose" />}
          </div>
          {advertMsg && <div className="success" style={{ margin: 0 }}>{advertMsg}</div>}
        </div>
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