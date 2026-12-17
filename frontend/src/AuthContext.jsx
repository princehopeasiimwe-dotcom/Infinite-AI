import React,{createContext,useContext,useState} from "react";import api from "./api";
const C=createContext(null);
export function AuthProvider({children}){const [user,setUser]=useState(localStorage.getItem("username"));const login=async(username,password)=>{const {data}=await api.post("/auth/token/",{username,password});localStorage.setItem("access",data.access);localStorage.setItem("refresh",data.refresh);localStorage.setItem("username",username);setUser(username);};const register=async(p)=>{await api.post("/auth/register/",p);await login(p.username,p.password);};const logout=()=>{localStorage.clear();setUser(null);};return <C.Provider value={{user,login,register,logout}}>{children}</C.Provider>}
export const useAuth=()=>useContext(C);
