import React, { useEffect, useState } from "react";
import api from "../api";
import { describeError } from "../errors";
import ListEditor, { ListText } from "../components/ListEditor";

const empty = { full_name: "", phone: "", location: "", headline: "", website: "", linkedin: "", career_level: "graduate", professional_summary: "", education: [], experience: [], skills: [], certifications: [], projects: [], languages: [], references: [] };
const withScheme = (v) => (v && !/^https?:\/\//i.test(v.trim()) ? `https://${v.trim()}` : v.trim());

export default function Profile() {
  const [f, setF] = useState(empty);
  const [loaded, setLoaded] = useState(false);
  const [msg, setMsg] = useState(null); // {ok, text}
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get("/profile/").then((r) => { setF({ ...empty, ...r.data }); setLoaded(true); })
      .catch((e) => setMsg({ ok: false, text: describeError(e, "Could not load your profile.") }));
  }, []);

  const set = (k, v) => setF((p) => ({ ...p, [k]: v }));
  const text = (k) => ({ value: f[k] || "", onChange: (e) => set(k, e.target.value) });

  const save = async (e) => {
    e.preventDefault();
    setBusy(true); setMsg(null);
    const payload = { ...f, website: withScheme(f.website || ""), linkedin: withScheme(f.linkedin || "") };
    ["id", "email_verified", "terms_accepted_at"].forEach((k) => delete payload[k]); // server-controlled
    try {
      const { data } = await api.patch("/profile/", payload);
      setF({ ...empty, ...data });
      setMsg({ ok: true, text: "Profile saved successfully." });
    } catch (x) { setMsg({ ok: false, text: describeError(x, "Could not save your profile. Check your entries.") }); }
    finally { setBusy(false); window.scrollTo({ top: 0, behavior: "smooth" }); }
  };

  if (!loaded && !msg) return <p className="muted">Loading your profile…</p>;
  if (!loaded) return <div className="error">{msg.text}</div>;

  return (
    <form onSubmit={save}>
      <div className="title-row">
        <div><small>YOUR INFORMATION</small><h1>Career profile</h1><p>Add information once and reuse it across your CVs.</p></div>
        <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save profile"}</button>
      </div>
      {msg && <div className={msg.ok ? "success" : "error"}>{msg.text}</div>}
      <section className="panel">
        <h2>Personal details</h2>
        <div className="grid">
          <label>Full name<input required {...text("full_name")} /></label>
          <label>Phone<input {...text("phone")} /></label>
          <label>Location<input placeholder="Kampala, Uganda" {...text("location")} /></label>
          <label>Professional headline<input {...text("headline")} /></label>
          <label>Website<input placeholder="yoursite.com" {...text("website")} /></label>
          <label>LinkedIn<input placeholder="linkedin.com/in/yourname" {...text("linkedin")} /></label>
          <label>Career level
            <select value={f.career_level} onChange={(e) => set("career_level", e.target.value)}>
              <option value="student">Student</option><option value="graduate">Fresh graduate</option>
              <option value="experienced">Experienced professional</option><option value="executive">Senior / executive</option>
            </select>
          </label>
          <label className="full">Professional summary<textarea rows="4" {...text("professional_summary")} /></label>
        </div>
      </section>
      <section className="panel">
        <ListEditor title="Education" value={f.education} set={(v) => set("education", v)} fields={["degree", "institution", "location", "start_date", "end_date", "details"]} />
        <ListEditor title="Work experience" value={f.experience} set={(v) => set("experience", v)} fields={["role", "company", "location", "start_date", "end_date", "description"]} />
        <ListText label="Skills (comma separated)" value={f.skills} onChange={(v) => set("skills", v)} />
        <ListText label="Certifications (comma separated)" value={f.certifications} onChange={(v) => set("certifications", v)} />
        <ListText label="Languages (comma separated)" value={f.languages} onChange={(v) => set("languages", v)} />
        <ListEditor title="Projects" value={f.projects} set={(v) => set("projects", v)} fields={["title", "role", "description"]} />
        <ListEditor title="References" value={f.references} set={(v) => set("references", v)} fields={["name", "position", "contact"]} />
        <p className="muted">Referee details are kept on our servers and printed on your CV. They are never sent to the AI.</p>
      </section>
      <button className="primary" disabled={busy}>{busy ? "Saving…" : "Save profile"}</button>
    </form>
  );
}