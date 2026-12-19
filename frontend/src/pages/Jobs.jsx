import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Briefcase, ExternalLink, MapPin, Sparkles } from "lucide-react";
import api from "../api";
import { describeError } from "../errors";

const when = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "");

// Open vacancies from outside job feeds, ranked by how well they fit the signed-in user's profile.
export default function Jobs() {
  const [data, setData] = useState(null);
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    setErr("");
    api.get("/jobs/", { params: term ? { q: term } : {} })
      .then((r) => setData(r.data))
      .catch((e) => setErr(describeError(e, "Could not load jobs.")));
  }, [term]);

  const search = (e) => { e.preventDefault(); setData(null); setTerm(q.trim()); };

  return (
    <>
      <div className="title-row"><div><small>OPPORTUNITIES</small><h1>Jobs for you</h1><p>Vacancies in Uganda that fit your profile, best matches first.</p></div></div>
      {err && <div className="error">{err}</div>}
      {data && !data.profile_ready && (
        <div className="panel empty"><Briefcase /><h3>Tell us about yourself first</h3>
          <p>Add your headline, skills and experience so we can find jobs that fit you.</p>
          <Link className="primary" to="/profile">Complete my profile</Link></div>
      )}
      {(!data || data.profile_ready) && (
        <>
          <form className="row jobs-search" onSubmit={search}>
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by title, company or place" maxLength="80" aria-label="Search jobs" />
            <button className="secondary">Search</button>
          </form>
          {!data && !err && <p className="muted">Loading…</p>}
          {data && data.results.length === 0 && (
            <div className="panel empty"><Briefcase /><h3>No matching jobs yet</h3>
              <p>{term ? "Nothing matches that search. Try fewer words." : "We check for new jobs regularly. Adding more skills to your profile also helps us find matches."}</p></div>
          )}
          {data && data.results.map((j) => (
            <article className="panel job" key={j.id}>
              <div className="job-top">
                <div><h2>{j.title}</h2>
                  <p className="muted">{[j.company, j.location].filter(Boolean).join(" · ")}</p></div>
                <span className={`match ${j.match >= 70 ? "high" : j.match >= 40 ? "mid" : ""}`} title="How well this job fits your profile">{j.match}% match</span>
              </div>
              {j.matched.length > 0 && <div className="chips">{j.matched.map((m) => <span key={m}>{m}</span>)}</div>}
              {j.excerpt && <p className="excerpt">{j.excerpt}{j.excerpt.length >= 280 ? "…" : ""}</p>}
              <p className="muted job-meta">
                {j.location && <span><MapPin size={12} /> {j.location}</span>}
                {j.posted_at && <span>Posted {when(j.posted_at)}</span>}
                {j.closing_at && <span>Closes {when(j.closing_at)}</span>}
                <span>via {j.source_label}</span>
              </p>
              <div className="row">
                <Link className="primary" to={`/builder?job=${j.id}`}><Sparkles size={14} /> Apply with Infinite AI</Link>
                <a className="secondary" href={j.url} target="_blank" rel="noopener noreferrer"><ExternalLink size={14} /> View original</a>
              </div>
            </article>
          ))}
          {data && data.total > data.results.length && <p className="muted">Showing the best {data.results.length} of {data.total} matches. Search to narrow them down.</p>}
        </>
      )}
    </>
  );
}