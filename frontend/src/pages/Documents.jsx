import React, { useEffect, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { FileText, Mail, Download, Lock } from "lucide-react";
import api from "../api";
import { describeError } from "../errors";
import { downloadFile } from "../lib/download";

export default function Documents() {
  const [cvs, setCvs] = useState([]);
  const [letters, setLetters] = useState([]);
  const [params] = useSearchParams();
  const [tab, setTab] = useState(params.get("tab") === "letter" ? "letter" : "cv");
  const [premium, setPremium] = useState(false);
  const [state, setState] = useState("loading"); // loading | ready | error
  const [msg, setMsg] = useState("");
  const loc = useLocation();

  const load = () =>
    Promise.all([api.get("/cvs/"), api.get("/letters/")])
      .then(([a, b]) => { setCvs(a.data); setLetters(b.data); setState("ready"); })
      .catch((e) => { setMsg(describeError(e, "Could not load your documents.")); setState("error"); });

  useEffect(() => { load(); api.get("/subscription/").then((r) => setPremium(r.data.is_active)).catch(() => {}); }, [loc.key]);

  const items = tab === "cv" ? cvs : letters;
  const path = tab === "cv" ? "cvs" : "letters";

  const download = (id, fmt) => { setMsg(""); downloadFile(`/${path}/${id}/export/?format=${fmt}`, `${tab}-${id}.${fmt}`).catch((e) => setMsg(e.message)); };
  const remove = async (id) => {
    if (!confirm("Delete this document?")) return;
    try { await api.delete(`/${path}/${id}/`); load(); } catch (e) { setMsg(describeError(e)); }
  };

  return (
    <>
      <div className="title-row">
        <div><small>YOUR DOCUMENT LIBRARY</small><h1>My documents</h1><p>All your saved CV versions and application letters.</p></div>
        <Link className="primary" to="/builder">+ New document</Link>
      </div>
      <div className="tabs">
        <button className={tab === "cv" ? "chosen" : ""} onClick={() => setTab("cv")}>CVs ({cvs.length})</button>
        <button className={tab === "letter" ? "chosen" : ""} onClick={() => setTab("letter")}>Letters ({letters.length})</button>
      </div>
      {msg && <div className="error">{msg}</div>}
      {state === "loading" && <p className="muted">Loading your documents…</p>}
      {state === "error" && <button className="secondary" onClick={load}>Try again</button>}
      {items.map((x) => (
        <div className="doc" key={x.id}>
          <span>{tab === "cv" ? <FileText /> : <Mail />}</span>
          <div><b>{x.title}</b><small>{x.target_role || x.company || "Document"} · {new Date(x.updated_at).toLocaleDateString()}</small></div>
          <Link className="secondary small" to={`/documents/${tab}/${x.id}`}>Review &amp; edit</Link>
          <button className="secondary small" onClick={() => download(x.id, "pdf")}><Download size={14} /> PDF</button>
          {premium
            ? <button className="secondary small" onClick={() => download(x.id, "docx")}><Download size={14} /> Word</button>
            : <Link className="secondary small" to="/subscription" title="Word export is a Premium feature"><Lock size={13} /> Word</Link>}
          <button className="remove" onClick={() => remove(x.id)}>Delete</button>
        </div>
      ))}
      {state === "ready" && !items.length && (
        <div className="panel empty"><FileText /><h3>No documents yet</h3><p>Create your first tailored CV or application letter.</p><Link className="primary" to="/builder">Create document</Link></div>
      )}
    </>
  );
}