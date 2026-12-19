import { createApi } from "./apiCore";

// Set VITE_API_URL in Vercel (Project > Settings > Environment Variables), then redeploy.
export const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000/api").replace(/\/+$/, "");

const api = createApi({
  baseURL: API_URL,
  storage: window.localStorage,
  onAuthLost: () => { window.localStorage.clear(); window.location.href = "/login"; },
});

export default api;