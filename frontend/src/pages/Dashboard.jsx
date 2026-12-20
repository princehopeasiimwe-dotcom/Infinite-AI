import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FileText, Mail, UserRound, Crown, Sparkles } from "lucide-react";
import api from "../api";
import { describeError } from "../errors";

export default function Dashboard() {
  const [d, setD] = useState(null);
  const [name, setName] = useState("there");
  const [err, setErr] = useState("");

  const load = () => {
    setErr("");
    Promise.all([api.get("/dashboard/"), api.get("/profile/")])
      .then(([a, b]) => { setD(a.data); setName(b.data.full_name?.split(" ")[0] || "there"); })
      .catch((e) => setErr(describeError(e, "Could not load your dashboard.")));
  };
  useEffect(load, []);

  const u = d?.ai_usage;
  const tiles = [
    [FileText, "CV documents", d?.cv_count ?? "—", "/documents"],
    [Mail, "Application letters", d?.letter_count ?? "—", "/documents?tab=letter"],
    [UserRound, "Profile", d ? (d.profile_complete ? "Complete" : "Incomplete") : "—", "/profile"],
    [Crown, "Membership", d ? (d.subscription?.is_active ? "Premium" : "Free") : "—", "/subscription"],
  ];

  return (
    <>
      <div className="title-row">
        <div><small>YOUR CAREER WORKSPACE</small><h1>Good to see you, {name}.</h1><p>Your next opportunity starts with a strong application.</p></div>
        <Link className="primary" to="/builder"><Sparkles size={16} /> Create a CV</Link>
      </div>
      {err && <div className="error">{err} <button className="secondary small" onClick={load}>Retry</button></div>}
      <div className="stats">
        {tiles.map(([Icon, title, value, to]) => <Link className="stat clickable" to={to} key={title}><Icon /><small>{title}</small><b>{value}</b></Link>)}
      </div>
      <div className="cols">
        <section className="panel">
          <h2>Start creating</h2>
          <Link className="action" to="/profile">Build your career profile <span>Add education, skills and experience →</span></Link>
          <Link className="action" to="/builder">Generate a tailored CV <span>Target a specific role →</span></Link>
          <Link className="action" to="/builder?advert=1">Snap or upload a job advert <span>Photograph a notice or flyer and apply →</span></Link>
          <Link className="action" to="/builder?type=letter">Write an application letter <span>Create a matching letter →</span></Link>
        </section>
        <section className="panel tinted">
          <Crown />
          <h2>Make every application count</h2>
          {u && <p>AI generations this month: <b>{u.used} of {u.limit}</b> used.</p>}
          <p>Free exports include an Infinite AI watermark. Upgrade for clean PDF and Word exports.</p>
          <Link className="primary" to="/subscription">Explore membership</Link>
        </section>
      </div>
    </>
  );
}