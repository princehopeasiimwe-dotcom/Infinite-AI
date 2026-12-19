import React, { createContext, useContext, useState } from "react";
import api from "./api";

const Ctx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(localStorage.getItem("username"));

  const login = async (username, password) => {
    const { data } = await api.post("/auth/token/", { username, password });
    localStorage.setItem("access", data.access);
    localStorage.setItem("refresh", data.refresh);
    localStorage.setItem("username", username);
    setUser(username);
  };

  const register = async (payload) => {
    await api.post("/auth/register/", payload);
    await login(payload.username, payload.password);
  };

  const logout = () => {
    const refresh = localStorage.getItem("refresh");
    localStorage.clear();
    setUser(null);
    // Revoke the refresh token on the server too. Fire and forget: signing out must never wait on the network.
    if (refresh) api.post("/auth/logout/", { refresh }, { timeout: 8000 }).catch(() => {});
  };

  return <Ctx.Provider value={{ user, login, register, logout }}>{children}</Ctx.Provider>;
}

export const useAuth = () => useContext(Ctx);