import React from "react";
import { Link } from "react-router-dom";
import { Briefcase, Camera, FileText, FolderOpen, PenLine, ShieldCheck, Sparkles, UserRound } from "lucide-react";
import { useAuth } from "../AuthContext";

// Public home page. Nothing here needs an account: signing in is only asked for when a card is opened.
const CARDS = [
  [Sparkles, "Create a tailored CV", "Paste a job description and get a CV matched to that role.", "/builder"],
  [Camera, "Snap or upload a job advert", "Photograph a notice or upload a flyer. We read it and fill in the job for you.", "/builder?advert=1"],
  [PenLine, "Write an application letter", "A cover letter for the job, based on your own details.", "/builder?type=letter"],
  [Briefcase, "Jobs for you", "Vacancies in Uganda that match your profile, with one-click applications.", "/jobs"],
  [UserRound, "Add your details", "Save your education, experience and skills once and reuse them for every application.", "/profile"],
  [FolderOpen, "My documents", "Open, edit and download the CVs and letters you made.", "/documents"],
];

const STEPS = [
  ["1", "Save your details", "Education, work experience, skills and referees. You only do this once."],
  ["2", "Choose the job", "Type it, paste the advert, or take a photo of it."],
  ["3", "Review and download", "Check the draft, edit anything, then download it as a PDF."],
];

export default function Landing() {
  const { user } = useAuth();
  return (
    <div className="landing">
      <header className="land-top">
        <Link to="/" className="land-brand"><span className="brand-icon"><FileText size={18} /></span>Infinite <i>AI</i></Link>
        <nav>
          {user
            ? <Link className="primary" to="/dashboard">Open my workspace</Link>
            : <><Link className="land-link" to="/login">Sign in</Link><Link className="primary" to="/register">Create account</Link></>}
        </nav>
      </header>

      <section className="land-hero">
        <small>CVS AND APPLICATION LETTERS, MADE FOR EACH JOB</small>
        <h1>Applying for a job? Start here.</h1>
        <p>Tell us about yourself once. Then pick a job, even from a photo of the advert, and get a CV and letter written for it.</p>
      </section>

      <section className="land-cards" aria-label="What would you like to do?">
        {CARDS.map(([Icon, title, text, to]) => (
          <Link key={to} to={to} className="land-card">
            <span className="land-icon"><Icon size={22} /></span>
            <h3>{title}</h3>
            <p>{text}</p>
            <em>{user ? "Open →" : "Sign in to continue →"}</em>
          </Link>
        ))}
      </section>

      <section className="land-steps">
        <h2>How it works</h2>
        <div>
          {STEPS.map(([n, t, d]) => <div key={n} className="land-step"><b>{n}</b><h4>{t}</h4><p>{d}</p></div>)}
        </div>
      </section>

      <section className="land-trust">
        <ShieldCheck size={20} />
        <p>The AI can reword and organise what you give it, but your employers, schools, dates and certificates stay exactly as you entered them. You review everything before you download.</p>
      </section>

      <footer className="land-foot">© 2026 Infinite AI</footer>
    </div>
  );
}