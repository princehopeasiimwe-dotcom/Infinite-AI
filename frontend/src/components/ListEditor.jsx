import React, { useEffect, useState } from "react";

// A textarea that edits a list of strings (skills, bullet points...). It keeps what the person is typing
// as raw text, so commas, spaces and blank lines survive while typing; it only re-reads the list when it
// is changed from outside (e.g. a row was removed).
export function ListText({ label, value, onChange, rows = 2, split = /,|\n/, join = ", ", placeholder }) {
  const parse = (text) => text.split(split).map((s) => s.replace(/[ \t]+/g, " ").trim()).filter(Boolean);
  const list = Array.isArray(value) ? value : [];
  const [text, setText] = useState(list.join(join));
  const signature = JSON.stringify(list);
  useEffect(() => {
    if (JSON.stringify(parse(text)) !== signature) setText(list.join(join));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);
  return (
    <label>
      {label}
      <textarea rows={rows} value={text} placeholder={placeholder}
        onChange={(e) => { setText(e.target.value); onChange(parse(e.target.value)); }} />
    </label>
  );
}

const LABELS = { start_date: "Start date", end_date: "End date", details: "Details", description: "Description", bullets: "Bullet points (one per line)" };
const LONG = ["description", "details"];

export default function ListEditor({ title, value, set, fields }) {
  const rows = Array.isArray(value) ? value : [];
  const update = (i, key, v) => set(rows.map((row, n) => (n === i ? { ...row, [key]: v } : row)));
  return (
    <section className="subsection">
      <div className="subhead">
        <h3>{title}</h3>
        <button type="button" className="secondary small" onClick={() => set([...rows, Object.fromEntries(fields.map((k) => [k, k === "bullets" ? [] : ""]))])}>+ Add</button>
      </div>
      {rows.map((row, i) => (
        <div className="array" key={i}>
          <button type="button" className="remove" onClick={() => set(rows.filter((_, n) => n !== i))}>Remove</button>
          <div className="grid">
            {fields.map((k) =>
              k === "bullets" ? (
                <div className="full" key={k}>
                  <ListText label={LABELS[k]} rows={4} split={/\n/} join={"\n"} value={row[k]} onChange={(v) => update(i, k, v)} />
                </div>
              ) : (
                <label key={k} className={LONG.includes(k) ? "full" : ""}>
                  {LABELS[k] || k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())}
                  {LONG.includes(k)
                    ? <textarea rows="3" value={row[k] || ""} onChange={(e) => update(i, k, e.target.value)} />
                    : <input value={row[k] || ""} onChange={(e) => update(i, k, e.target.value)} />}
                </label>
              )
            )}
          </div>
        </div>
      ))}
    </section>
  );
}