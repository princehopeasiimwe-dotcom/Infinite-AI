import React from "react";

export default function AuthShell({ eyebrow = "YOUR CAREER, PRESENTED BETTER", heading = "Make your next opportunity count.", text = "Create tailored CVs and application letters with an AI-assisted career workspace.", children }) {
  return (
    <div className="auth">
      <section className="auth-left">
        <div className="brand">▣ Infinite AI <i>AI</i></div>
        <div><small>{eyebrow}</small><h1>{heading}</h1><p>{text}</p></div>
        <small>© 2026 Infinite AI</small>
      </section>
      <section className="auth-right">{children}</section>
    </div>
  );
}