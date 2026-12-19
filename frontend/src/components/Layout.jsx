import React from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { FileText, LayoutDashboard, UserRound, FolderOpen, Crown, LogOut, Sparkles, Settings } from "lucide-react";
import { useAuth } from "../AuthContext";
import VerifyBanner from "./VerifyBanner";

const links = [
  [LayoutDashboard, "Overview", "/"],
  [UserRound, "My profile", "/profile"],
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
        <div className="brand"><span className="brand-icon"><FileText /></span>CareerForge <i>AI</i></div>
        <p className="side-label">WORKSPACE</p>
        <nav>
          {links.map(([Icon, name, to]) => (
            <NavLink end={to === "/"} key={to} to={to} className={({ isActive }) => (isActive ? "nav active" : "nav")}>
              <Icon size={18} />{name}
            </NavLink>
          ))}
        </nav>
        <div className="side-bottom">
          <b>{user}</b>
          <button onClick={() => { logout(); nav("/login"); }}><LogOut size={15} /> Sign out</button>
        </div>
      </aside>
      <main>
        <header className="topbar">Career workspace <span>● Secure workspace</span></header>
        <div className="content"><VerifyBanner /><Outlet /></div>
      </main>
    </div>
  );
}