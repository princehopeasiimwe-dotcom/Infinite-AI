import React from "react";

// A paper-style preview of the CV or letter, built from the content being edited (saved or not),
// so people can read it as an employer would before downloading. The downloaded PDF/Word file uses the
// chosen template's own fonts and spacing, so exact styling differs slightly.
const list = (v) => (Array.isArray(v) ? v.filter((x) => typeof x === "string" ? x.trim() : x) : []);
const dates = (a, b) => [a, b].filter(Boolean).join(" – ");

function Section({ title, children }) {
  return <section className="pv-sec"><h3>{title}</h3>{children}</section>;
}

function Bullets({ items }) {
  const b = list(items);
  return b.length ? <ul>{b.map((x, i) => <li key={i}>{x}</li>)}</ul> : null;
}

export default function DocPreview({ kind, content = {}, profile = {}, email = "", watermark }) {
  const contact = [profile.phone, email, profile.location, profile.linkedin, profile.website].filter(Boolean).join("  |  ");
  const c = content;
  return (
    <div className="paper-wrap">
      <div className="paper" aria-label="Document preview">
        {watermark && <div className="pv-mark" aria-hidden="true">INFINITE AI</div>}
        <h2 className="pv-name">{profile.full_name || "Your Name"}</h2>
        {kind === "cv" && c.target_role && <p className="pv-role">{c.target_role}</p>}
        {contact && <p className="pv-contact">{contact}</p>}
        <hr />
        {kind === "cv" ? (
          <>
            {c.professional_summary && <Section title="Professional summary"><p>{c.professional_summary}</p></Section>}
            {list(c.skills).length > 0 && <Section title="Skills"><p>{list(c.skills).join("  •  ")}</p></Section>}
            {list(c.experience).length > 0 && (
              <Section title="Work experience">
                {list(c.experience).map((e, i) => (
                  <div className="pv-item" key={i}>
                    <div className="pv-head"><b>{[e.role, e.company].filter(Boolean).join(", ")}</b><span>{dates(e.start_date, e.end_date)}</span></div>
                    {e.location && <em>{e.location}</em>}
                    {e.description && <p>{e.description}</p>}
                    <Bullets items={e.bullets} />
                  </div>
                ))}
              </Section>
            )}
            {list(c.education).length > 0 && (
              <Section title="Education">
                {list(c.education).map((e, i) => (
                  <div className="pv-item" key={i}>
                    <div className="pv-head"><b>{[e.degree, e.institution].filter(Boolean).join(", ")}</b><span>{dates(e.start_date, e.end_date)}</span></div>
                    {e.details && <p>{e.details}</p>}
                  </div>
                ))}
              </Section>
            )}
            {list(c.certifications).length > 0 && <Section title="Certifications"><Bullets items={c.certifications} /></Section>}
            {list(c.projects).length > 0 && (
              <Section title="Projects">
                {list(c.projects).map((p, i) => (
                  <div className="pv-item" key={i}>
                    <div className="pv-head"><b>{[p.title, p.role].filter(Boolean).join(" – ")}</b></div>
                    {p.description && <p>{p.description}</p>}
                    <Bullets items={p.bullets} />
                  </div>
                ))}
              </Section>
            )}
            {list(c.languages).length > 0 && <Section title="Languages"><p>{list(c.languages).join(", ")}</p></Section>}
            {list(c.references).length > 0 && (
              <Section title="Referees">
                {list(c.references).map((r, i) => <p key={i}><b>{r.name}</b>{r.position ? `, ${r.position}` : ""}{r.contact ? ` – ${r.contact}` : ""}</p>)}
              </Section>
            )}
          </>
        ) : (
          <div className="pv-letter">
            {c.date && <p>{c.date}</p>}
            {(c.recipient || c.recipient_address) && <p style={{ whiteSpace: "pre-line" }}>{[c.recipient, c.recipient_address].filter(Boolean).join("\n")}</p>}
            {c.subject && <p><b>{c.subject}</b></p>}
            {c.greeting && <p>{c.greeting}</p>}
            {list(c.paragraphs).map((p, i) => <p key={i}>{p}</p>)}
            {c.closing && <p>{c.closing}</p>}
            <p><b>{c.signature || profile.full_name}</b></p>
          </div>
        )}
      </div>
    </div>
  );
}