// Network layer, kept free of browser-only globals so it can be tested in Node.
import axios from "axios";

// Calls that must NOT trigger a token refresh when they answer 401 (wrong password, bad link...).
const NO_REFRESH = ["/auth/token/", "/auth/register/", "/auth/password-reset/", "/auth/verify-email/", "/auth/logout/"];

export function createApi({ baseURL, storage, onAuthLost }) {
  const api = axios.create({ baseURL, timeout: 120000 }); // AI generation can take a minute
  let refreshing = null; // the one refresh currently in flight, shared by every waiting request

  api.interceptors.request.use((config) => {
    const token = storage.getItem("access");
    if (token) config.headers.Authorization = `Bearer ${token}`;
    return config;
  });

  // The backend rotates refresh tokens: each refresh returns a NEW refresh token and revokes the old one.
  // So (1) always store the new one, and (2) never refresh twice at once with the same token, or the
  // second call is rejected and the user is wrongly signed out.
  function refreshTokens() {
    if (!refreshing) {
      refreshing = axios
        .post(`${baseURL}/auth/token/refresh/`, { refresh: storage.getItem("refresh") }, { timeout: 30000 })
        .then(({ data }) => {
          storage.setItem("access", data.access);
          if (data.refresh) storage.setItem("refresh", data.refresh);
          return data.access;
        })
        .finally(() => { refreshing = null; });
    }
    return refreshing;
  }

  api.interceptors.response.use(
    (response) => response,
    async (error) => {
      const original = error.config;
      const skip = NO_REFRESH.some((p) => original?.url?.startsWith(p));
      if (error.response?.status === 401 && original && !original._retry && !skip && storage.getItem("refresh")) {
        original._retry = true;
        try {
          const access = await refreshTokens();
          original.headers.Authorization = `Bearer ${access}`;
          return api(original);
        } catch (refreshError) {
          // Sign out only if the server really rejected the refresh token. A sleeping or unreachable
          // server (no response) must not log people out.
          if (refreshError.response && [400, 401].includes(refreshError.response.status)) onAuthLost();
        }
      }
      return Promise.reject(error);
    }
  );
  return api;
}