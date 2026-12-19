import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Download, Eye, Pencil } from "lucide-react";
import api from "../api";
import { describeError } from "../errors";
import { downloadFile } from "../lib/download";
import ListEditor, { ListText } from "../components/ListEditor";
import DocPreview from "../components/DocPreview";

// Review and correct what the AI wrote before downloading.
export default function Editor() {
  const { kind, id } = useParams();
  const isCv = kind === "cv";
  const base = isCv ? "cvs" : "letters";
  const [doc, setDoc] = useState(null);
  const [premium, setPremium] = useState(false);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [view, setView] = useState("edit");
  const [profile, setProfile] = useState({});
  const [email, setEmail] = useState("");

  useEffect(() => {
    setDoc(null);
    api.get(`/${base}/${id}/`).then((r) => setDoc(r.data)).catch((e) => setMsg({ ok: false, text: describeError(e, "Could not load this document.") }));
    api.get("/profile/").then((r) => setProfile(r.data)).catch(() => {});
    api.get("/account/").then((r) => setEmail(r.data.email || "")).catch(() => {});
    api.get("/subscription/").then((r) => setPremium(r.data.is_active)).catch(() => {});
  }, [base, id]);

  if (!doc) return msg ? <div className="error">{msg.text} <Link to="/documents">Back to documents</Link></div> : <p className="muted">Loading…</p>;

  const c = doc.content || {};
  const setC = (key, value) => setDoc((d) => ({ ...d, content: { ...d.content, [key]: value } }));
  const field = (key, label, long) => (
    <label className={long ? "full" : ""}>{label}
      {long ? <textarea rows="5" value={c[key] || ""} onChange={(e) => setC(key, e.target.value)} /> : <input value={c[key] || ""} onChange={(e) => setC(key, e.target.value)} />}
    </label>
  );

  const save = async () => {
    setBusy(true); setMsg(null);
    try {
      const { data } = await api.patch(`/${base}/${id}/`, { title: doc.title, content: doc.content });
      setDoc(data);
      setMsg({ ok: true, text: "Saved. Your downloads will include these changes." });
    } catch (x) { setMsg({ ok: false, text: describeError(x, "Could not save your changes.") }); }
    finally { setBusy(false); }
  };
  const download = async (fmt) => {
    setMsg(null);
    try { await downloadFile(`/${base}/${id}/export/?format=${fmt}`, `${kind}-${id}.${fmt}`); }
    catch (x) { setMsg({ ok: false, text: x.message }); }
  };

  return (
    <>
      <div className="title-row">
        <div><small>REVIEW &amp; EDIT</small><h1>{doc.title}</h1><p>Check every line. Fix anything that is not accurate before you apply.</p></div>
        <div className="row">
          <button className="primary" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save changes"}</button>
          <button className="secondary" onClick={() => download("pdf")}><Download size={14} /> PDF</button>
          {premium && <button className="secondary" onClick={() => download("docx")}><Download size={14} /> Word</button>}
        </div>
      </div>
      {c.ai_notice && <div className="notice">{c.ai_notice}</div>}
      {msg && <div className={msg.ok ? "success" : "error"}>{msg.text}</div>}
      <div className="tabs">
        <button type="button" className={view === "edit" ? "chosen" : ""} onClick={() => setView("edit")}><Pencil size={13} /> Edit</button>
        <button type="button" className={view === "preview" ? "chosen" : ""} onClick={() => setView("preview")}><Eye size={13} /> Preview</button>
      </div>
      {view === "preview" && (
        <>
          <p className="muted">This is how your {isCv ? "CV" : "letter"} reads, including any edits you have not saved yet. {!premium && "Free downloads carry a light watermark."} Downloads use the template's own fonts and spacing.</p>
          <DocPreview kind={isCv ? "cv" : "letter"} content={c} profile={profile} email={email} watermark={!premium} />
        </>
      )}
      <div hidden={view !== "edit"}>
      <section className="panel">
        <label>Document title<input value={doc.title} onChange={(e) => setDoc({ ...doc, title: e.target.value })} /></label>
      </section>
      {isCv ? (
        <section className="panel">
          <div className="grid">{field("professional_summary", "Professional summary", true)}</div>
          <ListText label="Skills (comma separated)" value={c.skills} onChange={(v) => setC("skills", v)} />
          <ListEditor title="Work experience" value={c.experience} set={(v) => setC("experience", v)} fields={["role", "company", "location", "start_date", "end_date", "description", "bullets"]} />
          <ListEditor title="Education" value={c.education} set={(v) => setC("education", v)} fields={["degree", "institution", "location", "start_date", "end_date", "details"]} />
          <ListText label="Certifications (comma separated)" value={c.certifications} onChange={(v) => setC("certifications", v)} />
          <ListEditor title="Projects" value={c.projects} set={(v) => setC("projects", v)} fields={["title", "role", "description", "bullets"]} />
          <ListText label="Languages (comma separated)" value={c.languages} onChange={(v) => setC("languages", v)} />
          <ListEditor title="References" value={c.references} set={(v) => setC("references", v)} fields={["name", "position", "contact"]} />
        </section>
      ) : (
        <section className="panel">
          <div className="grid">
            {field("date", "Date")}{field("recipient", "Recipient")}{field("recipient_address", "Recipient address (only if the advert gives one)", true)}{field("subject", "Subject")}{field("greeting", "Greeting")}{field("closing", "Closing")}{field("signature", "Signature")}
          </div>
          <ListText label="Letter body (separate paragraphs with a blank line)" rows={12} split={/\n\s*\n/} join={"\n\n"} value={c.paragraphs} onChange={(v) => setC("paragraphs", v)} />
        </section>
      )}
      <button className="primary" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save changes"}</button>
      </div>
    </>
  );
}