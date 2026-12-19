import React from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Briefcase, FileText, LayoutDashboard, UserRound, FolderOpen, Crown, LogOut, Sparkles, Settings } from "lucide-react";
import { useAuth } from "../AuthContext";
import VerifyBanner from "./VerifyBanner";

const links = [
  [LayoutDashboard, "Overview", "/dashboard"],
  [UserRound, "My profile", "/profile"],
  [Briefcase, "Jobs for you", "/jobs"],
  [Sparkles, "Create documents", "/builder"],
  [FolderOpen, "My documents", "/documents"],
  [Crown, "Subscription", "/subscription"],
  [Settings, "Account", "/account"],
];

export default function Layout() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  return (
    <div className="shell">
      <aside className="sidebar">
        <Link to="/" className="brand"><span className="brand-icon"><FileText /></span>Infinite <i>AI</i></Link>
        <p className="side-label">WORKSPACE</p>
        <nav>
          {links.map(([Icon, name, to]) => (
            <NavLink key={to} to={to} className={({ isActive }) => (isActive ? "nav active" : "nav")}>
              <Icon size={18} />{name}
            </NavLink>
          ))}
        </nav>
        <div className="side-bottom">
          <b>{user}</b>
          <button onClick={() => { logout(); nav("/"); }}><LogOut size={15} /> Sign out</button>
        </div>
      </aside>
      <main>
        <header className="topbar">Career workspace <span>● Secure workspace</span></header>
        <div className="content"><VerifyBanner /><Outlet /></div>
      </main>
    </div>
  );
}